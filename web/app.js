"use strict";
const $ = (q) => document.querySelector(q);
const view = $("#view"),
  progress = $("#progress"),
  warn = $("#alert"),
  dialog = $("dialog");
let user = null,
  token = "",
  route = "",
  epoch = 0,
  refreshTimer,
  flash = "",
  pending = 0;
const staff = () => user && user.role !== "student";
const isAdmin = () => user?.role === "admin";
const titleCase = (s) =>
  s.replaceAll("_", " ").replace(/^./, (v) => v.toUpperCase());
const date = (stamp) => new Date(stamp * 1000).toLocaleString();
function el(tag, text, cls, parent) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  if (parent) parent.append(n);
  return n;
}
function card(parent = view) {
  return el("section", null, "card", parent);
}
function block(parent, cls = "actions") {
  return el("div", null, cls, parent);
}
function hint(parent, msg) {
  return el("small", msg, "", parent);
}
function heading(parent, text) {
  return el("h2", text, "", parent);
}
function para(parent, text, cls) {
  return el("p", text, cls, parent);
}
function badge(p, msg) {
  return el(
    "span",
    titleCase(msg),
    ["answered", "published", "resolved", "active", "up", "passed"].includes(
      msg,
    )
      ? "badge"
      : "badge pending",
    p,
  );
}
function fail(e) {
  const dest = dialog.open ? $("#dialog") : warn;
  if (dest === warn) {
    warn.hidden = false;
    warn.textContent = e.message;
    warn.scrollIntoView({ block: "nearest" });
  } else {
    const n = para(dest, e.message);
    n.setAttribute("role", "alert");
  }
}
async function action(node, fn) {
  if (node.ariaBusy === "true") return;
  node.ariaBusy = "true";
  node.disabled = true;
  warn.hidden = true;
  const current = epoch;
  try {
    await fn();
  } catch (e) {
    if (current === epoch) fail(e);
  } finally {
    node.disabled = false;
    node.ariaBusy = "false";
  }
}
function btn(p, text, fn, cls = "") {
  const b = el("button", text, cls, p);
  b.type = "button";
  b.onclick = () => action(b, fn);
  return b;
}
function field(p, label, name, type = "text", options) {
  const l = el("label", label, "", p);
  const f = el(
    type === "textarea" ? "textarea" : type === "select" ? "select" : "input",
    null,
    "",
    l,
  );
  if (f.tagName === "INPUT") f.type = type;
  f.required = true;
  f.name = name;
  if (options) for (const opt of options) f.add(new Option(opt[1], opt[0]));
  return f;
}
function submit(f, text, fn, cls = "primary") {
  const b = el("button", text, cls, f);
  b.type = "submit";
  f.onsubmit = (e) => {
    e.preventDefault();
    action(b, () => fn(Object.fromEntries(new FormData(f))));
  };
  return b;
}
function details(p, title, open = false) {
  const d = el("details", null, "", p);
  el("summary", title, "", d);
  d.open = open;
  return d;
}
function modal(title) {
  const body = $("#dialog");
  body.replaceChildren();
  heading(body, title).id = "title";
  if (!dialog.open) dialog.showModal();
  return body;
}
function intro(title, description) {
  el("h1", title, "", view);
  para(view, description, "lead");
}
async function api(path, data) {
  const signal = epoch;
  const cfg = { headers: {}, cache: "no-store" };
  if (data !== undefined) {
    cfg.method = "POST";
    cfg.headers["X-CSRF-Token"] = token;
    if (data instanceof FormData) cfg.body = data;
    else {
      cfg.headers["Content-Type"] = "application/json";
      cfg.body = JSON.stringify(data);
    }
  }
  pending++;
  progress.textContent =
    path === "ask" ? "Checking published sources…" : "Working…";
  try {
    const r = await fetch("/api/" + path, cfg);
    const body = await r.json().catch(() => ({}));
    if (!r.ok) {
      if (r.status === 401 && user) {
        user = null;
        flash = "Your session expired. Sign in again.";
        await start();
      }
      throw new Error(
        (body.detail || "The request failed.") +
          (r.status >= 500
            ? " Reference " + (body.request_id || r.status)
            : ""),
      );
    }
    if (signal !== epoch) throw new Error("Page changed.");
    return body;
  } finally {
    if (--pending === 0) progress.textContent = "";
  }
}
function go(page) {
  // Replace the old form before a user or password manager can fill it.
  // pushState doesn't schedule a second hashchange after this render.
  if (location.hash !== "#" + page) history.pushState(null, "", "#" + page);
  return render();
}
function appearance() {
  $("#theme").textContent =
    document.documentElement.dataset.theme === "dark"
      ? "Light mode"
      : "Dark mode";
}
$("#theme").onclick = () => {
  const next =
    document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = next;
  try {
    localStorage.setItem("cc-appearance", next);
  } catch {}
  appearance();
};
appearance();
$("#exit").onclick = () =>
  action($("#exit"), async () => {
    await api("logout", {});
    user = null;
    history.replaceState(null, "", "#login");
    await start();
  });
async function start() {
  const session = await api("session");
  token = session.csrf;
  user = session.user;
  await render();
}
function nav() {
  $("aside").hidden = !user;
  $("#exit").hidden = !user;
  const n = $("nav");
  n.replaceChildren();
  $("#who").replaceChildren();
  if (!user) return;
  const routes = {
    ask: "Ask",
    sources: "Sources",
    history: "History",
    escalations: "Escalations",
  };
  if (user.role === "student") routes.notifications = "Notifications";
  if (staff())
    Object.assign(routes, {
      documents: "Documents",
      review: "Review queue",
      feedback: "Feedback",
      evaluation: "Evaluation",
    });
  if (isAdmin()) Object.assign(routes, { users: "Users", audit: "Audit log" });
  routes.account = "Account";
  if (!Object.hasOwn(routes, route)) route = "ask";
  el("strong", user.email, "", $("#who"));
  hint($("#who"), titleCase(user.role));
  for (const [key, label] of Object.entries(routes)) {
    if (key === "documents" || key === "users")
      hint(n, key === "documents" ? "Policy management" : "Administration");
    const a = el("a", label, "", n);
    a.href = "#" + key;
    if (key === route) a.setAttribute("aria-current", "page");
    if (key === "notifications") a.id = "notifications";
  }
  document.title = routes[route] + " · ClauseCheck";
}
async function render() {
  const turn = ++epoch;
  clearTimeout(refreshTimer);
  dialog.close();
  $("#dialog").replaceChildren();
  view.replaceChildren();
  warn.hidden = true;
  route = location.hash.slice(1) || "ask";
  nav();
  if (flash) {
    const m = para(view, flash, "badge");
    m.setAttribute("role", "status");
    flash = "";
  }
  $("#main").focus({ preventScroll: true });
  window.scrollTo(0, 0);
  if (!user) {
    auth();
    return;
  }
  try {
    if (!staff()) {
      const data = await api("notifications?limit=1");
      if (turn !== epoch) return;
      if (data.unread)
        $("#notifications").textContent += " (" + data.unread + ")";
    }
    await {
      ask,
      sources,
      history: recent,
      escalations,
      notifications,
      documents,
      review: documents,
      feedback,
      users,
      audit,
      evaluation,
      account,
    }[route]();
  } catch (e) {
    if (turn === epoch) fail(e);
  }
}
function auth() {
  const signup = route === "register",
    recover = route === "recover";
  const title = signup
    ? "Create a student account"
    : recover
      ? "Reset your password"
      : "Sign in";
  document.title = title + " · ClauseCheck";
  const box = card();
  el("h1", title, "", box);
  para(
    box,
    signup
      ? "New accounts have student access. An administrator assigns staff roles."
      : recover
        ? "Use the single-use code provided by an administrator."
        : "Ask about campus rules, check the source and follow up with the policy team.",
    "lead",
  );
  const f = el("form", null, "", box);
  if (recover)
    field(f, "Reset code", "token", "password").autocomplete = "one-time-code";
  else field(f, "Email address", "email", "email").autocomplete = "username";
  const pass = field(
    f,
    recover ? "New password" : "Password",
    "password",
    "password",
  );
  pass.maxLength = 128;
  pass.autocomplete = signup || recover ? "new-password" : "current-password";
  if (signup || recover) {
    pass.minLength = 12;
    hint(f, "Use 12 to 128 characters.");
  }
  const line = block(f);
  const b = el("button", title, "primary", line);
  b.type = "submit";
  btn(
    line,
    signup || recover ? "Back to sign in" : "Register",
    () => go(signup || recover ? "login" : "register"),
    "link",
  );
  if (!signup && !recover)
    btn(box, "I have a reset code", () => go("recover"), "link");
  f.onsubmit = (e) => {
    e.preventDefault();
    action(b, async () => {
      const data = Object.fromEntries(new FormData(f));
      if (signup || recover) {
        await api(signup ? "register" : "recover", data);
        flash = signup
          ? "Account created. Sign in to continue."
          : "Password changed. Sign in again.";
        f.reset();
        const s = await api("session");
        token = s.csrf;
        return go("login");
      }
      const result = await api("login", data);
      user = result.user;
      token = result.csrf;
      f.reset();
      go("ask");
    });
  };
}
async function paged(
  parent,
  path,
  item,
  empty = "There are no records here yet.",
  offset = 0,
  limit = 12,
) {
  const data = await api(
    path +
      (path.includes("?") ? "&" : "?") +
      "offset=" +
      offset +
      "&limit=" +
      limit,
  );
  parent.replaceChildren();
  if (!data.items.length) para(card(parent), empty, "muted");
  for (const row of data.items) item(row, parent);
  if (offset || data.more) {
    const a = block(parent);
    const jump = async (n) => {
      await paged(parent, path, item, empty, n, limit);
      parent.scrollIntoView({ block: "start" });
    };
    if (offset) btn(a, "Previous", () => jump(Math.max(0, offset - limit)));
    hint(a, "Page " + (1 + Math.floor(offset / limit)));
    if (data.more) btn(a, "Next", () => jump(offset + limit));
  }
}
function cite(p, c) {
  const label =
    c.source +
    " · " +
    c.section +
    " · revision " +
    c.version +
    " · page " +
    c.page;
  btn(
    p,
    label,
    () => {
      const body = modal(c.section);
      hint(body, label);
      para(body, c.text, "source");
      hint(
        body,
        "Quoted evidence from this answer’s snapshot. Check Sources for the current revision.",
      );
    },
    "link",
  );
}
function output(p, part, original, i) {
  const b = card(p);
  const title = block(b, "line");
  heading(title, part.question || "Answer");
  badge(title, part.status);
  el("blockquote", part.answer, "", b);
  para(b, part.reason, "muted");
  for (const c of part.citations) cite(b, c);
  if (part.retrieval_note) hint(b, part.retrieval_note);
  if (Object.keys(part.follow_ups || {}).length) {
    const buttons = block(b);
    for (const [label, choice] of Object.entries(part.follow_ups))
      btn(buttons, label, () => {
        const text = original.parts?.length
          ? original.parts
              .map((v, j) => (i === j ? choice : v.question))
              .join("\n")
          : choice;
        return askAgain(text);
      });
  }
  if (part.candidates?.length) {
    const d = details(b, "Inspect retrieval");
    hint(
      d,
      "Candidates inform ranking. Only cited passages support this answer.",
    );
    if (part.retrieval_query)
      para(d, "Search wording · " + part.retrieval_query);
    for (const c of part.candidates) {
      el("hr", null, "", d);
      cite(d, c);
      hint(
        d,
        Object.entries(c.scores)
          .map(([k, v]) => k + " " + v)
          .join(" · "),
      );
    }
  }
}
function present(p, q, r, saved = false, escalated = false, vote = null) {
  p.replaceChildren();
  const head = block(p, "line");
  heading(head, saved ? "Saved answer" : "Your question");
  badge(head, r.status);
  para(p, q);
  if (saved) hint(p, "Historical snapshot. Ask again to check current policy.");
  if (r.interpreted && r.interpreted !== q)
    hint(p, "Interpreted as “" + r.interpreted + "” · " + r.planner);
  if (r.parts?.length) {
    r.parts.forEach((part, i) => output(p, part, r, i));
    if (r.comparison) para(card(p), r.comparison);
  } else output(p, r, r, 0);
  const f = card(p);
  heading(f, "Was this useful?");
  hint(f, "Rating shares this question and answer with your policy team.");
  const a = block(f),
    msg = hint(f, vote ? "Your rating · " + vote : "");
  for (const [value, label] of [
    ["up", "Helpful"],
    ["down", "Needs work"],
  ])
    btn(a, label, async () => {
      await api("feedback/" + r.request_id, { value });
      msg.textContent = "Rating saved · " + label;
    });
  btn(a, "Copy answer", async () => {
    await navigator.clipboard.writeText(
      r.answer +
        "\n" +
        r.citations
          .map(
            (c) =>
              c.source +
              " · " +
              c.section +
              " · v" +
              c.version +
              ", p. " +
              c.page,
          )
          .join("\n"),
    );
    msg.textContent = "Copied.";
  });
  if (saved) btn(a, "Ask again", () => askAgain(q));
  if (user.role === "student" && r.status !== "answered" && !escalated) {
    const box = details(f, "Escalate to a policy manager");
    hint(
      box,
      "This sends your question and message to the campus policy team.",
    );
    const form = el("form", null, "", box);
    field(form, "What needs checking?", "message", "textarea").maxLength = 2000;
    submit(form, "Send request", async (d) => {
      await api("escalations/" + r.request_id, d);
      flash = "Your request has been sent.";
      go("escalations");
    });
  }
  if (escalated) hint(f, "Already sent to the policy team.");
  if (!saved) hint(p, "Snapshot " + r.snapshot + " · " + r.latency_ms + " ms");
}
let askAgain = () => {};
async function ask() {
  intro(
    "Ask a policy question",
    "Describe your situation in your own words. Include the relevant item, date or percentage. Avoid personal identifiers.",
  );
  const f = el("form", null, "card", view);
  const q = field(f, "Question", "question", "textarea");
  q.maxLength = 500;
  q.rows = 4;
  const counter = hint(f, "0 / 500");
  q.oninput = () => (counter.textContent = q.value.length + " / 500");
  const a = block(f, "inline");
  const mode = field(a, "Answer format", "mode", "select", [
    ["local", "Answer with reasoning"],
    ["quote", "Exact quotation"],
  ]);
  const b = el("button", "Ask question", "primary", a);
  b.type = "submit";
  const follow = field(
    f,
    " Use my previous answer for this follow-up",
    "follow",
    "checkbox",
  );
  follow.required = false;
  follow.parentNode.hidden = true;
  const result = block(view, "answer");
  let previous = null;
  const send = async (text, linked) => {
    if (!text.trim() || text.length > 500)
      throw new Error("Use at most 500 characters. Split longer requests.");
    const data = { question: text, mode: mode.value };
    if (linked && previous) data.context = previous;
    const r = await api("ask", data);
    previous = r.request_id;
    follow.parentNode.hidden = false;
    follow.checked = false;
    follow.parentNode.className = "actions";
    q.value = "";
    q.oninput();
    samples.hidden = true;
    present(result, text, r);
    result.scrollIntoView({ block: "start" });
  };
  f.onsubmit = (e) => {
    e.preventDefault();
    action(b, () => send(q.value, follow.checked));
  };
  q.onkeydown = (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      f.requestSubmit(b);
    }
  };
  askAgain = async (text) => {
    q.value = text;
    q.oninput();
    await send(text, false);
  };
  const samples = card();
  const title = block(samples, "line");
  heading(title, "Try a question");
  const choices = block(samples, "grid");
  let mixed = false,
    pos = 0;
  const demo = await api("sources?limit=50");
  const examples = demo.items.some((v) => v.demo)
    ? [
        [
          "How long can I keep a library book?",
          "How do I renew it?",
          "Where can I reserve a room for group study?",
          "What is the campus bus pass fee?",
          "How do I replace a lost student ID?",
          "When can visitors enter the hostel?",
        ],
        [
          "What documents do I need for an exam and a bus pass?",
          "How long can I keep a camera, a laptop and a library book?",
          "How do I renew it? Where can I book a study room?",
          "I have 74.5% attendance. Can I register for placements? When must I return a camera?",
        ],
      ]
    : [demo.items.map((d) => "What are the rules for " + d.section + "?"), []];
  if (!demo.items.length) {
    samples.replaceChildren();
    para(
      samples,
      "No published documents yet. You can still send an unanswered question to the policy team.",
    );
    return;
  }
  if (demo.items.some((v) => v.demo))
    hint(
      samples,
      "Fictional teaching policies are included. Check the cited source before acting.",
    );
  function show() {
    choices.replaceChildren();
    const list = examples[Number(mixed)];
    for (let i = 0; i < Math.min(3, list.length); i++) {
      const sample = list[(pos + i) % list.length];
      btn(choices, sample, () => {
        q.value = sample;
        q.oninput();
        q.focus();
      });
    }
  }
  const controls = block(title);
  if (examples[1].length) {
    const toggle = btn(controls, "Mixed questions", () => {
      mixed = !mixed;
      pos = 0;
      toggle.textContent = mixed ? "Single questions" : "Mixed questions";
      show();
    });
  }
  if (examples[0].length > 3)
    btn(controls, "Shuffle", () => {
      pos++;
      show();
    });
  show();
}
async function recent() {
  intro(
    "History",
    "Only you can see your saved questions. Earlier answers may cite a superseded revision.",
  );
  askAgain = async (text) => {
    history.replaceState(null, "", "#ask");
    await render();
    await askAgain(text);
  };
  const list = block(view, "list");
  await paged(
    list,
    "questions",
    (r, p) => {
      const c = card(p),
        t = block(c, "line");
      hint(t, date(r.created));
      badge(t, r.status);
      btn(
        c,
        r.question,
        async () => {
          const saved = await api("questions/" + r.id);
          const dest = block(c, "result");
          c.replaceChildren(dest);
          present(
            dest,
            r.question,
            saved.result,
            true,
            saved.escalated,
            saved.feedback,
          );
        },
        "link",
      );
    },
    "Your questions and cited answers will appear here.",
  );
}

function bodyPages(parent, row) {
  hint(
    parent,
    row.source +
      " · " +
      row.section +
      " · revision " +
      row.version +
      " · " +
      (row.demo ? "Fictional demo" : titleCase(row.audience)) +
      " · " +
      date(row.updated),
  );
  if (row.error) para(parent, row.error);
  if (row.timeline)
    hint(
      parent,
      row.timeline
        .map((s) => titleCase(s.status) + " (" + date(s.created) + ")")
        .join(" → "),
    );
  if (row.text)
    row.text.split("\f").forEach((page, i) => {
      el("hr", null, "", parent);
      hint(parent, "Page " + (i + 1));
      para(parent, page, "source");
    });
}
async function sources() {
  intro(
    "Published sources",
    "Read the current policies available to your account. Search by document, section or text.",
  );
  const f = el("form", null, "inline", view);
  const query = field(f, "Search policies", "q", "search");
  query.required = false;
  query.maxLength = 80;
  const list = block(view, "list");
  const fetchRows = () =>
    paged(
      list,
      "sources?q=" + encodeURIComponent(query.value),
      (r, p) => {
        const box = card(p);
        const line = block(box, "line");
        heading(line, r.source);
        badge(line, r.demo ? "fictional demo" : r.audience);
        btn(
          box,
          r.section + " · Revision " + r.version,
          async () => {
            const row = await api("sources/" + r.id);
            bodyPages(modal(row.section), row);
          },
          "link",
        );
      },
      "No published policies match this search.",
    );
  submit(f, "Search", fetchRows);
  await fetchRows();
}
function fileForm(parent) {
  const f = el("form", null, "", parent),
    g = block(f, "grid");
  field(g, "Document name", "source").maxLength = 100;
  field(g, "Section", "section").maxLength = 100;
  const h = block(f, "grid");
  const v = field(h, "Revision", "version", "number");
  v.min = 1;
  v.value = 1;
  field(h, "Audience", "audience", "select", [
    ["campus", "Whole workspace"],
    ["staff", "Policy staff only"],
  ]);
  const file = field(f, "Choose a file", "file", "file");
  file.accept = ".txt,.md,.pdf";
  hint(
    f,
    "UTF-8 text, Markdown or PDF · 3 MB · 30 pages · 80,000 extracted characters. Review OCR output and tables before publishing.",
  );
  submit(f, "Upload for processing", async () => {
    if (file.files[0].size > 3000000) throw new Error("File exceeds 3 MB.");
    const r = await api("documents", new FormData(f));
    flash = "File submitted. Processing continues in the background.";
    f.reset();
    await render();
    if (r.status === "uploaded") watch();
  });
}
function watch() {
  clearTimeout(refreshTimer);
  refreshTimer = setTimeout(() => {
    if (route === "documents" && !dialog.open && !$("details[open]")) render();
  }, 2500);
}
async function documents() {
  const review = route === "review";
  intro(
    review ? "Review queue" : "Documents",
    review
      ? "Check all pages, dates, source and audience. Publishing replaces the current revision in this workspace."
      : "Each upload creates an immutable revision. The current version stays active until a replacement is published.",
  );
  if (!review) fileForm(details(view, "Upload a revision"));
  const toolbar = block(view, "inline");
  const filter = review
    ? null
    : field(
        toolbar,
        "Status",
        "status",
        "select",
        [
          "all",
          "uploaded",
          "processing",
          "draft",
          "review",
          "published",
          "archived",
          "failed",
        ].map((s) => [s, titleCase(s)]),
      );
  const list = block(view, "list");
  const open = async (id) => {
    const r = await api("documents/" + id);
    const m = modal(r.section);
    bodyPages(m, r);
    if (r.status === "review")
      hint(
        m,
        "Verify the extracted text against the original. This action affects student answers.",
      );
    const steps = {
      draft: [
        ["review", "Submit for review"],
        ["archived", "Archive draft"],
      ],
      review: [
        ["published", "Publish revision"],
        ["draft", "Return to draft"],
      ],
      published: [["archived", "Archive"]],
      failed: [["archived", "Archive failed upload"]],
    };
    const a = block(m);
    for (const [status, label] of steps[r.status] || [])
      btn(
        a,
        label,
        async () => {
          if (
            ["archived", "published"].includes(status) &&
            !confirm(label + " for " + r.source + " · " + r.section + "?")
          )
            return;
          await api("documents/" + r.id, { status });
          dialog.close();
          flash = "Status updated to " + status + ".";
          await render();
        },
        status === "archived" ? "" : "primary",
      );
  };
  const listRows = () =>
    paged(
      list,
      "documents?status=" + (review ? "review" : filter.value),
      (r, p) => {
        const b = card(p);
        const line = block(b, "line");
        heading(line, r.source);
        badge(line, r.status);
        btn(
          b,
          r.section + " · Revision " + r.version,
          () => open(r.id),
          "link",
        );
        hint(
          b,
          (r.demo ? "Fictional demo · " : "") +
            titleCase(r.audience) +
            " · " +
            date(r.updated),
        );
        if (r.error) para(b, r.error);
        if (
          ["uploaded", "processing"].includes(r.status) &&
          filter?.value === "all"
        )
          watch();
      },
      review
        ? "No revisions are waiting for review."
        : "No documents in this view.",
    );
  if (filter) filter.onchange = () => action(filter, listRows);
  btn(toolbar, "Refresh", listRows);
  await listRows();
}
async function escalations() {
  intro(
    "Escalations",
    staff()
      ? "Only questions explicitly referred to your team appear here. Publish a missing policy in Documents and reply here to notify the student."
      : "See your requests and responses from policy managers.",
  );
  if (staff()) btn(view, "Open documents", () => go("documents"));
  await paged(
    block(view, "list"),
    "escalations",
    (r, p) => {
      const c = card(p),
        l = block(c, "line");
      hint(l, date(r.created));
      badge(l, r.status);
      heading(c, r.question);
      para(c, r.message);
      hint(
        c,
        r.timeline
          .map((i) => titleCase(i.status) + " · " + date(i.created))
          .join(" → "),
      );
      if (r.reply) {
        el("hr", null, "", c);
        heading(c, "Staff response");
        para(c, r.reply);
      } else if (staff()) {
        const f = el("form", null, "", c);
        field(f, "Response to student", "message", "textarea").maxLength = 2000;
        submit(f, "Respond and resolve", async (d) => {
          await api("escalations/" + r.id + "/respond", d);
          flash = "Response sent.";
          await render();
        });
      }
    },
    "No requests yet.",
  );
}
async function notifications() {
  intro("Notifications", "Replies from the policy team.");
  await paged(
    block(view, "list"),
    "notifications",
    (r, p) => {
      const c = card(p);
      hint(c, date(r.created));
      heading(c, r.question);
      para(c, r.reply);
      if (!r.seen)
        btn(c, "Mark as read", async () => {
          await api("notifications/" + r.id, {});
          await render();
        });
      else hint(c, "Read");
    },
    "No notifications yet.",
  );
}
async function feedback() {
  intro(
    "Feedback",
    "Ratings submitted to your workspace. Student identities are omitted.",
  );
  await paged(
    block(view, "list"),
    "feedback",
    (r, p) => {
      const c = card(p),
        line = block(c, "line");
      badge(line, r.feedback === "up" ? "helpful" : "needs work");
      hint(line, date(r.created));
      heading(c, r.question);
      para(c, r.answer, "source");
      for (const s of r.citations) cite(c, s);
    },
    "No answers have been rated yet.",
  );
}
async function users() {
  intro(
    "User administration",
    "Changes revoke all active sessions for the selected user. The public campus accepts new students. Private workspaces require assignment.",
  );
  const create = details(view, "Create a workspace"),
    f = el("form", null, "inline", create);
  field(f, "Workspace name", "name").maxLength = 90;
  submit(f, "Create", async (d) => {
    await api("workspaces", d);
    flash = "Workspace created.";
    await render();
  });
  const spaces = [];
  let more = true;
  while (more) {
    const r = await api("workspaces?offset=" + spaces.length);
    more = r.more;
    spaces.push(...r.items.map((x) => [x.id, x.name]));
  }
  await paged(block(view, "list"), "users", (u, p) => {
    const c = card(p);
    heading(c, u.email);
    if (u.id === user.id) {
      hint(
        c,
        "Your account · " +
          titleCase(u.role) +
          " · " +
          spaces.find((s) => s[0] === u.workspace)?.[1],
      );
      return;
    }
    const f = el("form", null, "inline", c);
    field(
      f,
      "Role",
      "role",
      "select",
      ["student", "policy_manager", "admin"].map((s) => [s, titleCase(s)]),
    ).value = u.role;
    field(f, "Workspace", "workspace", "select", spaces).value = u.workspace;
    submit(f, "Save access", async (d) => {
      if (
        !confirm(
          "Assign " +
            titleCase(d.role) +
            " access to " +
            u.email +
            " and revoke all their sessions?",
        )
      )
        return;
      await api("users/" + u.id, d);
      flash = "Access updated.";
      await render();
    });
    if (u.role !== "admin")
      btn(
        c,
        "Issue password reset",
        async () => {
          if (
            !confirm(
              "Verify the student's identity first. Disable the current password and sign this user out?",
            )
          )
            return;
          const result = await api("users/" + u.id + "/reset", {});
          const body = modal("One-time reset code");
          para(
            body,
            "Deliver this code privately to " +
              u.email +
              ". It expires in 15 minutes. Close this window when done.",
          );
          para(body, result.token, "source");
        },
        "link",
      );
  });
}
async function audit() {
  intro(
    "Audit log",
    "Administrative actions, authentication events and workflow changes. Times are in your local time zone.",
  );
  await paged(block(view, "list"), "audit", (r, p) => {
    const c = card(p),
      l = block(c, "line");
    heading(l, r.action);
    hint(l, date(r.created));
    para(c, r.email || "System or unknown account");
    if (r.target) hint(c, "Target · " + r.target);
  });
}
async function evaluation() {
  intro(
    "Evaluation",
    "Recent workspace activity and reproducible evaluations on fictional policy documents.",
  );
  const stats = await api("stats");
  const cards = block(view, "grid");
  for (const [name, value] of [
    ["Recent questions", stats.queries],
    ["Fully answered", stats.answered],
    ["Helpful ratings", stats.helpful + " / " + stats.rated],
    [
      "95th percentile",
      stats.p95_ms === null ? "No data" : stats.p95_ms + " ms",
    ],
  ]) {
    const c = card(cards);
    hint(c, name);
    el("strong", value, "metric", c);
  }
  hint(
    view,
    "Last 200 queries · " +
      stats.database +
      " · worker " +
      (stats.worker ? "running" : "offline"),
  );
  const f = block(view, "actions");
  const choice = field(f, "Saved benchmark", "split", "select", [
    ["independent", "Fresh questions"],
    ["challenge", "Advanced challenge"],
    ["holdout", "Regression"],
    ["dev", "Development"],
    ["challenge-before", "Challenge before"],
    ["first-run", "First evaluation"],
  ]);
  const rows = block(view, "list");
  async function show() {
    const d = await api("evaluation?split=" + choice.value);
    rows.replaceChildren();
    const s = d.summary;
    heading(rows, s.passed + " / " + s.total + " passed");
    para(
      rows,
      s.answer_pass +
        " supported answers and " +
        s.refusals +
        " correct refusals. " +
        (d.matches_current
          ? "The document snapshot matches this workspace."
          : "This saved run used a different source snapshot."),
      "muted",
    );
    hint(
      rows,
      "Pass criteria check the expected section and key phrases or a refusal. Scores do not measure all future questions.",
    );
    if (s.citations !== undefined)
      hint(
        rows,
        "Exact citations · " +
          s.exact_citations +
          " of " +
          s.citations +
          " · Mean reciprocal rank at 3 · " +
          s.hybrid_mrr3,
      );
    const methods = details(rows, "Compare retrieval methods");
    for (const [key, n] of Object.entries(s.top1))
      para(
        methods,
        key +
          " · first " +
          n +
          " / " +
          s.answerable +
          " · top three " +
          s.recall3[key] +
          " / " +
          s.answerable,
      );
    for (const r of d.cases) {
      const box = details(
        rows,
        (r.passed ? "Pass" : "Miss") + " · " + r.question,
      );
      para(box, "Expected · " + (r.expected || "Abstain"));
      para(box, r.answer);
      hint(box, r.reason);
      hint(
        box,
        "Method · " +
          r.method +
          " · Hybrid rank " +
          (r.positions.hybrid || "outside top three"),
      );
      btn(
        box,
        "Try this question",
        async () => {
          history.replaceState(null, "", "#ask");
          await render();
          await askAgain(r.question);
        },
        "link",
      );
    }
  }
  choice.onchange = () => action(choice, show);
  await show();
}
function account() {
  intro("Account", "Change your password to sign out on every device.");
  const c = card();
  heading(c, user.email);
  hint(c, titleCase(user.role));
  const f = el("form", null, "", c);
  field(f, "Current password", "current", "password").autocomplete =
    "current-password";
  const next = field(f, "New password", "password", "password");
  next.autocomplete = "new-password";
  next.minLength = 12;
  next.maxLength = 128;
  hint(f, "Use 12 to 128 characters.");
  submit(f, "Change password", async (d) => {
    await api("password", d);
    user = null;
    flash = "Password changed. Sign in again.";
    await start();
  });
}
dialog.addEventListener("close", () => $("#dialog").replaceChildren());
$(".skip").onclick = (e) => {
  e.preventDefault();
  $("#main").focus();
};
window.addEventListener("hashchange", () => {
  if (location.hash === "#main") {
    $("#main").focus();
    return;
  }
  render();
});
window.addEventListener("pageshow", (e) => {
  if (e.persisted) location.reload();
});
start().catch(fail);
