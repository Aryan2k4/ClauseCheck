"""Evaluate the original fixture in isolation. No user documents or saved queries."""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

import numpy as np

from clausecheck.evidence import (
    MARGIN,
    MAX_LOGIT_FLOOR,
    MIN_DENSE,
    READER_DENSE,
    READER_FLOOR,
)
from clausecheck.models import load_models
from clausecheck.storage import Repository
from fetch_models import MODEL_SET, ROOT


def benchmark(split, output=None):
    if split not in {"dev", "holdout", "challenge", "independent"}:
        raise ValueError("Unknown benchmark")
    db = Repository("sqlite://")
    index = db.index(load_models())
    db.close()
    with (ROOT / "bench" / f"{split}.tsv").open(encoding="utf-8") as f:
        tests = list(csv.DictReader(f, delimiter="|"))
    cases = []
    verified = {p.id: p for p in index.passages}
    for case in tests:
        q = case["question"]
        result = index.ask(q)
        ranks = index.rank(q)
        expected = case["source"], case["section"]
        answerable = bool(case["source"])

        def target(p):
            return (p.source, p.section) == expected

        def find(ids):
            return next((j for j, i in enumerate(ids, 1) if target(index.passages[i])), 0)

        positions = dict(
            tfidf=find(ranks["lexical"]),
            embedding=find(ranks["dense"]),
            hybrid=find([h["position"] for h in ranks["hybrid"][:3]]),
        )
        substantiated = (
            bool(result["citations"])
            and (result["citations"][0]["source"], result["citations"][0]["section"]) == expected
        )
        terms = all(s.lower() in result["answer"].lower() for s in case["must contain"].split(";"))
        correct = bool(substantiated and terms) if answerable else result["status"] == "unsupported"
        exact = all(
            c["id"] in verified
            and all(
                c[k] == getattr(verified[c["id"]], k)
                for k in ("source", "section", "version", "page", "part", "text")
            )
            for c in result["citations"]
        )
        correct = (
            correct and exact and (bool(result["citations"]) if answerable else not result["citations"])
        )
        cases.append(
            dict(
                question=q,
                expected=" / ".join(expected) if answerable else None,
                required=case["must contain"],
                positions=positions,
                passed=correct,
                citations_match=exact,
                **result,
            )
        )
        print(
            "OK" if correct else "MISS",
            q,
            result["method"],
            round(ranks["hybrid"][0]["rerank"], 2),
            round(ranks["hybrid"][0]["dense"], 2),
            result["answer"][:110],
        )
    known = [r for r in cases if r["expected"]]
    unknown = [r for r in cases if not r["expected"]]
    report = dict(
        split=split,
        snapshot=index.snapshot,
        models=MODEL_SET,
        thresholds=dict(
            logit=MAX_LOGIT_FLOOR,
            cosine=MIN_DENSE,
            margin=MARGIN,
            reader_margin=READER_FLOOR,
            reader_cosine=READER_DENSE,
        ),
        total=len(cases),
        answerable=len(known),
        unsupported=len(unknown),
        passed=sum(r["passed"] for r in cases),
        answer_pass=sum(r["passed"] for r in known),
        refusals=sum(r["status"] == "unsupported" for r in unknown),
        false_answers=sum(r["status"] == "answered" for r in unknown),
        recall3={
            m: sum(bool(r["positions"][m]) for r in known) for m in ("tfidf", "embedding", "hybrid")
        },
        top1={m: sum(r["positions"][m] == 1 for r in known) for m in ("tfidf", "embedding", "hybrid")},
        exact_citations=sum(len(r["citations"]) for r in cases if r["citations_match"]),
        citations=sum(len(r["citations"]) for r in cases),
        hybrid_mrr3=round(
            sum(1 / r["positions"]["hybrid"] if r["positions"]["hybrid"] else 0 for r in known)
            / max(len(known), 1),
            4,
        ),
        outcomes=dict(Counter(r["method"] for r in cases)),
        median_ms=round(float(np.median([r["latency_ms"] for r in cases])), 1),
        p95_ms=round(float(np.percentile([r["latency_ms"] for r in cases], 95)), 1),
        api_cost_usd=0,
        generated_tokens=sum(r["generated_tokens"] for r in cases),
    )
    print(json.dumps(report, indent=2))
    dest = Path(output) if output else ROOT / "reports" / f"{split}.json"
    dest.parent.mkdir(exist_ok=True, parents=True)
    dest.write_text(
        json.dumps(dict(summary=report, cases=cases), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["dev", "holdout", "challenge", "independent"], default="dev")
    parser.add_argument("--output", help="Optional path for an independent run")
    args = parser.parse_args()
    benchmark(args.split, args.output)
