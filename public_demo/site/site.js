"use strict";
const byId = (id) => document.getElementById(id);
const form = byId("form"),
  field = byId("q"),
  notice = byId("notice"),
  answer = byId("answer");
const sourceDialog = document.querySelector("dialog");
let busy = false;
const sources = new Map();
const art = {
  "Library Guide": "book",
  "Equipment Guide": "camera",
  "Examination Rules": "paper",
  "IT Services": "wifi",
  "Placement Handbook": "case",
  "Residential Handbook": "home",
  "Student Services": "campus",
};
function add(parent, tag, text, cls = "") {
  const n = document.createElement(tag);
  n.textContent = text;
  n.className = cls;
  parent.append(n);
  return n;
}
let dark = matchMedia("(prefers-color-scheme: dark)").matches;
try {
  const c = localStorage.getItem("cc-demo");
  if (c) dark = c === "dark";
} catch {}
function theme() {
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  byId("theme").textContent = dark ? "Light mode" : "Dark mode";
}
byId("theme").onclick = () => {
  dark = !dark;
  theme();
  try {
    localStorage.setItem("cc-demo", document.documentElement.dataset.theme);
  } catch {}
};
theme();
let context = null;
const baseHint = field.placeholder;
function useTopic(topic) {
  context = topic;
  const box = byId("context");
  box.replaceChildren();
  box.hidden = !topic;
  field.placeholder = topic ? "Ask about this topic using “it”." : baseHint;
  if (topic) {
    add(box, "span", "Follow-up about " + topic.subject);
    add(box, "button", "Remove").onclick = (e) => {
      e.preventDefault();
      useTopic(null);
      field.focus();
    };
    box.querySelector("button").type = "button";
  }
}
function showArchive(panel, row) {
  const details = add(panel, "details", "", "revision");
  const summary = add(details, "summary", "Revision history");
  let pending = false;
  details.ontoggle = async () => {
    if (!details.open || pending) return;
    pending = true;
    const body = add(details, "div", "Checking earlier versions…", "why");
    try {
      const res = await fetch("/api/revisions/" + encodeURIComponent(row.id));
      if (!res.ok) throw Error();
      const r = await res.json();
      if (r.id !== row.id || r.version !== row.version) throw Error();
      body.replaceChildren();
      if (!r.previous.length) {
        body.textContent =
          "This is the first published revision in the sample library.";
        return;
      }
      for (const prev of r.previous) {
        add(body, "strong", "Revision " + prev.version + " → " + r.version);
        add(
          body,
          "p",
          "Crossed out = old wording. Underlined = current wording.",
          "note",
        );
        const line = add(body, "p", "");
        for (const change of prev.changes) {
          const tag = { same: "span", removed: "del", added: "ins" }[
            change.kind
          ];
          add(line, tag, change.text);
          line.append(document.createTextNode(" "));
        }
      }
    } catch {
      body.textContent = "Could not check older versions.";
      const retry = add(body, "button", "Try again", "choice");
      retry.onclick = () => {
        pending = false;
        body.remove();
        details.ontoggle();
      };
    }
  };
  summary.setAttribute("aria-label", "Revision history for " + row.section);
}
function explain(row, part) {
  if (!part.candidates?.length) return;
  const trace = add(row, "details", "", "trace");
  add(
    trace,
    "summary",
    part.status === "answered"
      ? "Inspect the evidence"
      : "Why was this left open?",
  );
  if (part.retrieval_query)
    add(trace, "p", "Additional search · " + part.retrieval_query);
  if (part.retrieval_note) add(trace, "p", part.retrieval_note);
  add(
    trace,
    "p",
    "These are the closest passages considered. A high similarity score alone cannot establish an answer. Scores are model outputs, not probabilities.",
  );
  const cited = new Set(part.citations.map((c) => c.id));
  for (const c of part.candidates) {
    const item = add(trace, "div", "", "hit");
    const btn = add(item, "button", c.source + " · " + c.section);
    btn.onclick = () => openSource([c]);
    add(
      item,
      "small",
      cited.has(c.id) ? "Cited in this answer" : "Considered only",
      cited.has(c.id) ? "used" : "",
    );
    const s = c.scores;
    const labels = [
      ["tfidf", "TF-IDF"],
      ["dense", "Cosine"],
      ["rerank", "Reranker"],
      ["reader", "Reader margin"],
    ];
    add(
      item,
      "small",
      labels
        .filter(([k]) => typeof s[k] === "number")
        .map(([k, label]) => label + " " + s[k].toFixed(3))
        .join("   ·   "),
    );
  }
  add(
    trace,
    "p",
    "TF-IDF measures matching terms. Cosine compares embeddings. The reranker scores a passage together with the question. When used, the reader compares a text span with giving no answer.",
  );
}
function saveProof(data, question) {
  const lines = [
    "ClauseCheck | Fictional campus policies",
    "Question: " + question,
    "Result: " + labels[data.status],
    "Policy snapshot: " + data.snapshot,
  ];
  if (data.interpreted !== question) lines.push("Search: " + data.interpreted);
  for (const [index, p] of (data.parts || [data]).entries()) {
    if (p.question) lines.push("", index + 1 + ". " + p.question);
    lines.push(p.answer, p.reason);
    for (const c of p.citations)
      lines.push(
        "Source: " +
          c.source +
          " / " +
          c.section +
          " / revision " +
          c.version +
          " / page " +
          c.page +
          " / " +
          c.id,
        "Passage: " + c.text,
      );
    if (!p.citations.length) lines.push("No source cited.");
  }
  if (data.comparison) lines.push("", data.comparison);
  lines.push("", "https://github.com/Aryan2k4/ClauseCheck");
  const link = document.createElement("a");
  link.download = "ClauseCheck-" + data.snapshot + ".txt";
  link.href = URL.createObjectURL(
    new Blob([lines.join("\r\n")], { type: "text/plain;charset=utf-8" }),
  );
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(link.href), 10000);
}
function filterLibrary() {
  const q = byId("filter")
    .value.trim()
    .toLocaleLowerCase()
    .split(/\s+/)
    .filter(Boolean);
  const root = byId("library");
  if (!sources.size) return;
  let count = 0;
  const buttons = [...root.querySelectorAll("button")];
  let pos = 0;
  for (const [name, rows] of sources) {
    const btn = buttons[pos++];
    const filtered = rows.filter((r) =>
      q.every((word) =>
        [name, r.section, r.text].join(" ").toLocaleLowerCase().includes(word),
      ),
    );
    btn.hidden = !filtered.length;
    if (filtered.length) count++;
    btn.onclick = () => openSource(filtered);
  }
  const total = [...sources.values()].reduce((n, rows) => n + rows.length, 0);
  byId("stats").textContent = q.length
    ? count === 1
      ? "1 matching guide"
      : count
        ? count + " matching guides"
        : "No matching rules. Try a shorter term."
    : sources.size + " guides · " + total + " published passages";
}
byId("filter").oninput = filterLibrary;

function openSource(rows) {
  const panel = byId("source");
  panel.replaceChildren();
  byId("title").textContent = rows[0].source;
  for (const row of rows) {
    add(panel, "h3", row.section);
    add(panel, "small", "Revision " + row.version + " · Page " + row.page);
    add(panel, "p", row.text);
    showArchive(panel, row);
  }
  sourceDialog.showModal();
  panel.scrollTop = 0;
}
byId("close").onclick = () => sourceDialog.close();
async function library() {
  const root = byId("library");
  root.replaceChildren();
  sources.clear();
  try {
    const res = await fetch("/api/sources");
    if (!res.ok) throw Error();
    const rows = await res.json();
    for (const row of rows) {
      if (!sources.has(row.source)) sources.set(row.source, []);
      sources.get(row.source).push(row);
    }
    byId("stats").textContent =
      sources.size + " guides · " + rows.length + " published passages";
    for (const [title, group] of sources) {
      const btn = add(root, "button", "");
      const ns = "http://www.w3.org/2000/svg",
        svg = document.createElementNS(ns, "svg"),
        use = document.createElementNS(ns, "use");
      svg.setAttribute("aria-hidden", "true");
      svg.setAttribute("viewBox", "0 0 68 56");
      use.setAttribute(
        "href",
        "/assets/subjects.svg#" + (art[title] || "book"),
      );
      svg.append(use);
      btn.append(svg);
      add(btn, "span", title);
      add(btn, "span", "›", "arrow").setAttribute("aria-hidden", "true");
      btn.onclick = () => openSource(group);
    }
    filterLibrary();
  } catch {
    byId("stats").textContent = "The policy library could not load.";
    add(root, "button", "Retry").onclick = library;
  }
}
const labels = {
  answered: "Answered",
  partial: "Partially answered",
  ambiguous: "Please clarify",
  unsupported: "No supporting rule",
};
function show(data, question) {
  answer.replaceChildren();
  answer.hidden = false;
  const banner = add(answer, "div", "", "row");
  add(banner, "h2", labels[data.status] || "Result");
  add(banner, "button", "Clear").onclick = () => {
    useTopic(null);
    field.value = "";
    update();
    answer.hidden = true;
    answer.replaceChildren();
    field.focus();
  };
  if (data.interpreted !== question)
    add(answer, "p", "Searched for “" + data.interpreted + "”", "note");
  if (data.parts) add(answer, "p", data.reason, "note");
  const parts = data.parts || [data];
  parts.forEach((part, i) => {
    const row = add(answer, "article", "");
    if (data.parts) add(row, "h3", i + 1 + ". " + part.question);
    add(row, "p", part.answer, "quote");
    if (
      part.reason &&
      part.reason !== "Exact passage from the current revision."
    )
      add(row, "p", part.reason, "why");
    for (const c of part.citations) {
      const btn = add(
        row,
        "button",
        c.source +
          " · " +
          c.section +
          " · Rev " +
          c.version +
          " · p. " +
          c.page,
        "citation",
      );
      btn.onclick = () => openSource([c]);
    }
    if (part.followup) {
      const btn = add(
        row,
        "button",
        "Ask about " + part.followup.subject,
        "topic",
      );
      btn.onclick = () => {
        useTopic(part.followup);
        field.value = "";
        update();
        field.focus();
        field.scrollIntoView({ block: "center" });
      };
    }
    explain(row, part);
    for (const [label, q] of Object.entries(part.follow_ups || {})) {
      add(row, "button", label, "choice").onclick = () => {
        const next = parts.map((p, j) => (i === j ? q : p.question)).join("\n");
        if (next.length <= 500) ask(next);
        else ask(q);
      };
    }
  });
  if (data.comparison) add(answer, "p", data.comparison, "comparison");
  const tools = add(answer, "div", "", "proof");
  add(tools, "button", "Save answer and citations").onclick = () =>
    saveProof(data, question);
  add(tools, "small", "Text file · " + data.snapshot);
  answer.focus({ preventScroll: true });
  answer.scrollIntoView({ block: "nearest" });
}
function update() {
  byId("count").textContent = field.value.length + " / 500";
}
async function ask(q, topic = null) {
  if (busy) return;
  q = q.trim();
  if (!q) {
    field.focus();
    return;
  }
  field.value = q;
  update();
  busy = true;
  if (!topic) useTopic(null);
  answer.hidden = true;
  field.readOnly = true;
  document
    .querySelectorAll("#examples button,.submit")
    .forEach((b) => (b.disabled = true));
  notice.textContent = "Checking current sources…";
  form.setAttribute("aria-busy", "true");
  const ctl = new AbortController(),
    timeout = setTimeout(() => ctl.abort(), 85000);
  try {
    const res = await fetch("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: q, context: topic?.token }),
      signal: ctl.signal,
    });
    const data = await res.json();
    if (!res.ok) {
      if (res.status === 409) useTopic(null);
      notice.textContent =
        typeof data.detail === "string"
          ? data.detail
          : "Please rephrase your question.";
      return;
    }
    notice.textContent = "";
    useTopic(null);
    show(data, q);
  } catch {
    notice.textContent =
      "Could not reach the policy desk. Your question is still here. Try again shortly.";
  } finally {
    busy = false;
    field.readOnly = false;
    clearTimeout(timeout);
    form.removeAttribute("aria-busy");
    document
      .querySelectorAll("#examples button,.submit")
      .forEach((b) => (b.disabled = false));
  }
}
field.oninput = update;
field.onkeydown = (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
    e.preventDefault();
    form.requestSubmit();
  }
};
form.onsubmit = (e) => {
  e.preventDefault();
  ask(field.value, context);
};
document
  .querySelectorAll("#examples button")
  .forEach((b) => (b.onclick = () => ask(b.textContent)));
library();
