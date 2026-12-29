"""CPU inference. Tokenizers and ONNX graphs are loaded once per process."""

import os
from functools import lru_cache

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

from fetch_models import LOCK, MODEL_DIR, valid


def session(folder, filename="model_quantized.onnx", *, compact=False):
    options = ort.SessionOptions()
    if compact:
        options.enable_cpu_mem_arena = False
        options.enable_mem_pattern = False
        options.add_session_config_entry("session.disable_prepacking", "1")
    options.intra_op_num_threads = int(os.getenv("CC_THREADS", "2"))
    options.inter_op_num_threads = 1
    return ort.InferenceSession(str(folder / filename), options, providers=["CPUExecutionProvider"])


def tokenizer(folder, length, pad):
    tok = Tokenizer.from_file(str(folder / "tokenizer.json"))
    tok.enable_truncation(max_length=length)
    tok.enable_padding(pad_id=0, pad_token=pad)
    return tok


def encode(tok, samples):
    seqs = tok.encode_batch(samples)
    return {
        key: np.asarray([getattr(x, field) for x in seqs], dtype=np.int64)
        for key, field in [
            ("input_ids", "ids"),
            ("attention_mask", "attention_mask"),
            ("token_type_ids", "type_ids"),
        ]
    }


class Models:
    def __init__(self, *, extractive_only=False):
        for name, spec in LOCK.items():
            if extractive_only and name == "flan-t5-small":
                continue
            for item in spec["files"]:
                if not valid(MODEL_DIR / name / item["path"].split("/")[-1], item):
                    raise RuntimeError(f"Missing or damaged {name}. Run python fetch_models.py.")
        dense = MODEL_DIR / "all-MiniLM-L6-v2"
        cross = MODEL_DIR / "ms-marco-MiniLM-L-6-v2"
        t5 = MODEL_DIR / "flan-t5-small"
        self.embed_tok = tokenizer(dense, 256, "[PAD]")
        self.cross_tok = tokenizer(cross, 384, "[PAD]")
        qa = MODEL_DIR / "roberta-base-squad2-ONNX"
        self.qa = session(qa, compact=extractive_only)
        self.encoder = session(dense, compact=extractive_only)
        self.reranker = session(cross, compact=extractive_only)
        if not extractive_only:
            self.gen_tok = tokenizer(t5, 512, "<pad>")
            self.reader = session(t5, "encoder_model_quantized.onnx")
            self.writer = session(t5, "decoder_model_quantized.onnx")
        self.qa_tok = Tokenizer.from_file(str(qa / "tokenizer.json"))
        self.qa_tok.enable_padding(pad_id=1, pad_token="<pad>")
        self.qa_tok.enable_truncation(max_length=384)

    def read_spans(self, question, texts):
        """Compare the best contiguous passage span against the no-answer token.

        Both logits at token zero represent the null answer. Exclude all question,
        separator and padding tokens from the span search. Keep offsets in the
        original text so a decoded token can never introduce a new fact.
        """
        pairs = self.qa_tok.encode_batch([(question, t) for t in texts])
        inputs = {
            "input_ids": np.asarray([p.ids for p in pairs], dtype=np.int64),
            "attention_mask": np.asarray([p.attention_mask for p in pairs], dtype=np.int64),
        }
        starts, ends = self.qa.run(["start_logits", "end_logits"], inputs)
        results = []
        for text, pair, start, end in zip(texts, pairs, starts, ends, strict=True):
            ids = np.flatnonzero(np.array([s == 1 for s in pair.sequence_ids]))
            if not len(ids):
                results.append(("", -100.0))
                continue
            # At most 35 tokens, including the first and last tokens.
            last = np.arange(len(ids))[:, None] + np.arange(min(len(ids), 35))
            scores = start[ids, None] + end[ids[last.clip(max=len(ids) - 1)]]
            scores[last >= len(ids)] = -np.inf
            i, offset = np.unravel_index(scores.argmax(), scores.shape)
            margin = scores[i, offset] - start[0] - end[0]
            offsets = pair.offsets
            span = text[offsets[ids[i]][0] : offsets[ids[i + offset]][1]]
            results.append((span.strip(), round(float(margin), 3)))
        return results

    def embed_batch(self, texts):
        inputs = encode(self.embed_tok, texts)
        states = self.encoder.run(["last_hidden_state"], inputs)[0]
        mask = inputs["attention_mask"][:, :, None].astype(np.float32)
        vectors = (states * mask).sum(axis=1) / mask.sum(axis=1).clip(min=1)
        return vectors / np.linalg.norm(vectors, axis=1, keepdims=True).clip(min=1e-9)

    def embed(self, texts):
        return np.vstack([self.embed_batch(texts[i : i + 16]) for i in range(0, len(texts), 16)])

    def rerank(self, question, texts):
        pairs = [(question, t) for t in texts]
        return self.reranker.run(["logits"], encode(self.cross_tok, pairs))[0][:, 0]

    def generate(self, question, context, max_tokens=28):
        """Greedy decoding, with the start and end IDs of the pinned FLAN-T5 model."""
        src = encode(
            self.gen_tok,
            [
                f"Answer the question based on the context.\nContext: {context}\nQuestion: {question}\nAnswer:"
            ],
        )
        src.pop("token_type_ids")
        memory = self.reader.run(["last_hidden_state"], src)[0]
        tokens = [0]
        for _ in range(max_tokens):
            logits = self.writer.run(
                ["logits"],
                {
                    "encoder_hidden_states": memory,
                    "encoder_attention_mask": src["attention_mask"],
                    "input_ids": np.array([tokens], dtype=np.int64),
                },
            )[0]
            next_id = int(np.argmax(logits[0, -1]))
            if next_id == 1:
                break
            tokens.append(next_id)
        return self.gen_tok.decode(tokens[1:], skip_special_tokens=True).strip(), len(tokens) - 1


@lru_cache(maxsize=1)
def load_models():
    return Models()
