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
function openSource(rows) {
  const panel = byId("source");
  panel.replaceChildren();
  byId("title").textContent = rows[0].source;
  for (const row of rows) {
    add(panel, "h3", row.section);
    add(panel, "small", "Revision " + row.version + " · Page " + row.page);
    add(panel, "p", row.text);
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
function show(data) {
  answer.replaceChildren();
  answer.hidden = false;
  const banner = add(answer, "div", "", "row");
  add(banner, "h2", labels[data.status] || "Result");
  add(banner, "button", "Clear").onclick = () => {
    field.value = "";
    update();
    answer.hidden = true;
    answer.replaceChildren();
    field.focus();
  };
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
    for (const [label, q] of Object.entries(part.follow_ups || {})) {
      add(row, "button", label, "choice").onclick = () => {
        const next = parts.map((p, j) => (i === j ? q : p.question)).join("\n");
        if (next.length <= 500) ask(next);
        else ask(q);
      };
    }
  });
  if (data.comparison) add(answer, "p", data.comparison, "comparison");
  answer.focus({ preventScroll: true });
  answer.scrollIntoView({ block: "nearest" });
}
function update() {
  byId("count").textContent = field.value.length + " / 500";
}
async function ask(q) {
  if (busy) return;
  q = q.trim();
  if (!q) {
    field.focus();
    return;
  }
  field.value = q;
  update();
  busy = true;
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
      body: JSON.stringify({ question: q }),
      signal: ctl.signal,
    });
    const data = await res.json();
    if (!res.ok) {
      notice.textContent =
        typeof data.detail === "string"
          ? data.detail
          : "Please rephrase your question.";
      return;
    }
    notice.textContent = "";
    show(data);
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
  ask(field.value);
};
document
  .querySelectorAll("#examples button")
  .forEach((b) => (b.onclick = () => ask(b.textContent)));
library();
