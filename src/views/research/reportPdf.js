// A designed PDF of a research report: the rendered Markdown reshaped into a document (cover, key figures, status
// callouts, numbered sections, explanation cards, bibliography) and saved through the browser's PDF engine
// ("Save as PDF" in the print dialog: vector text, selectable, links kept). The HTML is react-markdown's output
// (no raw HTML from the report), so it is safe to copy into the frame.

const CSS = `
@page {
  size: A4; margin: 16mm 15mm 18mm;
  @bottom-left { content: "Helix · research synthesis of published literature, not medical advice"; font: 7.5pt "Segoe UI", sans-serif; color: #8a8a99; }
  @bottom-right { content: "Page " counter(page) " of " counter(pages); font: 7.5pt "Segoe UI", sans-serif; color: #8a8a99; }
}
* { box-sizing: border-box; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
:root { --ink: #14141b; --ink-2: #4a4a57; --ink-3: #8a8a99; --line: #e4e4ec; --soft: #f6f6fa;
        --cyan: #0891b2; --magenta: #c026d3; --ok: #059669; --ok-bg: #ecfdf5; --warn: #b45309; --warn-bg: #fffbeb;
        --bad: #dc2626; --bad-bg: #fef2f2; }
html, body { margin: 0; background: #fff; color: var(--ink); }
body { font: 10pt/1.55 "Inter", "Segoe UI", system-ui, -apple-system, Helvetica, Arial, sans-serif; }
a { color: var(--cyan); text-decoration: none; }

/* cover */
.cover { position: relative; padding: 0 0 14pt; margin-bottom: 14pt; border-bottom: 1px solid var(--line); }
.stripe { height: 5pt; border-radius: 3pt; background: linear-gradient(90deg, var(--cyan), var(--magenta)); margin-bottom: 14pt; }
.brand { display: flex; align-items: center; gap: 7pt; font-size: 8pt; letter-spacing: .18em; text-transform: uppercase; color: var(--ink-3); }
.brand b { color: var(--ink); letter-spacing: .22em; }
.mark { width: 14pt; height: 14pt; border-radius: 4pt; background: linear-gradient(135deg, var(--cyan), var(--magenta)); }
h1.title { font-size: 22pt; line-height: 1.15; margin: 10pt 0 4pt; letter-spacing: -.01em; }
.meta { color: var(--ink-3); font-size: 8.5pt; }
.chips { display: flex; flex-wrap: wrap; gap: 5pt; margin: 9pt 0 0; }
.chip { font-size: 7.5pt; font-weight: 600; letter-spacing: .04em; text-transform: uppercase; padding: 2.5pt 7pt; border-radius: 20pt;
        border: 1px solid var(--line); color: var(--ink-2); background: var(--soft); }
.chip.ok { color: var(--ok); background: var(--ok-bg); border-color: #a7f3d0; }
.chip.warn { color: var(--warn); background: var(--warn-bg); border-color: #fde68a; }
.chip.bad { color: var(--bad); background: var(--bad-bg); border-color: #fecaca; }
.figures { display: grid; grid-template-columns: repeat(4, 1fr); gap: 7pt; margin: 12pt 0 0; }
.figure { border: 1px solid var(--line); border-radius: 6pt; padding: 7pt 9pt; }
.figure .n { font-size: 15pt; font-weight: 700; letter-spacing: -.01em; }
.figure .l { font-size: 7.5pt; color: var(--ink-3); text-transform: uppercase; letter-spacing: .06em; }
.callouts { margin: 12pt 0 0; display: grid; gap: 5pt; }
.callout { border-radius: 6pt; padding: 6pt 10pt; font-size: 8.8pt; border: 1px solid var(--line); background: var(--soft); color: var(--ink-2); }
.callout.ok { background: var(--ok-bg); border-color: #a7f3d0; color: #065f46; }
.callout.warn { background: var(--warn-bg); border-color: #fde68a; color: #78350f; }
.callout.bad { background: var(--bad-bg); border-color: #fca5a5; color: #7f1d1d; }
.callout.emergency { background: var(--bad); border-color: var(--bad); color: #fff; font-size: 10pt; padding: 10pt 12pt; }
.callout.emergency strong { display: block; font-size: 12pt; margin-bottom: 2pt; letter-spacing: .02em; }
.disclaimer { margin: 11pt 0 0; font-size: 8pt; color: var(--ink-3); }

/* body */
.doc { counter-reset: sec; }
.doc h2 { counter-increment: sec; font-size: 13pt; margin: 18pt 0 6pt; padding-top: 2pt; break-after: avoid; display: flex; gap: 7pt; align-items: baseline; }
.doc h2::before { content: counter(sec, decimal-leading-zero); font-size: 8.5pt; font-weight: 700; color: #fff; padding: 1.5pt 5pt;
                  border-radius: 4pt; background: linear-gradient(135deg, var(--cyan), var(--magenta)); }
.doc h3 { font-size: 10.5pt; margin: 0 0 4pt; break-after: avoid; display: flex; gap: 6pt; align-items: baseline; }
.doc h4 { font-size: 9.5pt; margin: 8pt 0 2pt; color: var(--ink-2); }
.doc p { margin: 0 0 6pt; orphans: 3; widows: 3; }
.doc ul, .doc ol { margin: 0 0 6pt; padding-left: 15pt; }
.doc li { margin: 0 0 3pt; }
.doc li::marker { color: var(--cyan); }
.doc table { border-collapse: collapse; width: 100%; font-size: 8.5pt; margin: 4pt 0 8pt; }
.doc th { text-align: left; background: var(--soft); color: var(--ink-2); font-weight: 600; }
.doc th, .doc td { border: 1px solid var(--line); padding: 3pt 5pt; vertical-align: top; }
.doc tr { break-inside: avoid; }
.doc code { font: 8.5pt "JetBrains Mono", Consolas, monospace; background: var(--soft); padding: 0 2pt; border-radius: 2pt; }
.doc sup { font-size: 6.5pt; } .doc sup a { color: var(--magenta); font-weight: 600; }
.doc blockquote { margin: 6pt 0; padding: 5pt 10pt; border-left: 3pt solid var(--cyan); background: var(--soft); border-radius: 0 5pt 5pt 0; }
.card { border: 1px solid var(--line); border-radius: 7pt; padding: 9pt 11pt 4pt; margin: 0 0 8pt; break-inside: avoid; }
.card.red-flag { border-color: #fca5a5; background: #fffafa; }
.rank { flex: none; width: 15pt; height: 15pt; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center;
        font-size: 8pt; font-weight: 700; color: #fff; background: linear-gradient(135deg, var(--cyan), var(--magenta)); transform: translateY(-1pt); }
.small-section, .small-section li, .small-section p { font-size: 8.3pt; color: var(--ink-2); }
.biblio ol li { padding-left: 2pt; }
.doc section.footnotes { font-size: 7.8pt; color: var(--ink-2); border-top: 1px solid var(--line); margin-top: 14pt; padding-top: 6pt; }
.doc section.footnotes h2 { display: none; }
.doc a.data-footnote-backref, .doc a[data-footnote-backref] { display: none; }
`;

const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const human = (s) => String(s ?? "").replace(/_/g, " ");
const tokens = (n) => (n >= 1e6 ? `${(n / 1e6).toFixed(2)}M` : `${Math.round((n || 0) / 1000)}k`);

function tone(line) {
  if (/^Emergency\b/.test(line)) return "emergency";
  if (/^Outcome: findings/.test(line)) return "ok";
  if (/^Outcome: (stopped|incomplete)/.test(line) || /^Safety: .*emergency/i.test(line)) return "bad";
  if (/^(Outcome|Safety|Research cut|Compact report|Review incomplete|Unresolved|Experimental)/.test(line)) return "warn";
  return "";
}

/** Reshape the rendered report: callouts out of the leading blockquotes, explanation cards, small sections. */
function reshape(html) {
  const doc = new DOMParser().parseFromString(`<div id="r">${html}</div>`, "text/html");
  const root = doc.getElementById("r");
  root.querySelector("h1")?.remove();
  let disclaimer = "";
  const callouts = [];
  for (const el of [...root.children]) {
    if (el.tagName === "H2") break;
    if (el.tagName === "P" && /not a medical diagnosis/.test(el.textContent)) {
      disclaimer = el.textContent.trim();
      el.remove();
    } else if (el.tagName === "BLOCKQUOTE") {
      const strong = el.querySelector("p > strong:first-child");
      if (strong && /^Emergency/.test(strong.textContent)) {
        const rest = [...el.querySelectorAll("p")].map((p) => p.textContent.replace(/^Emergency\.\s*/, "").trim()).filter(Boolean);
        callouts.push({ tone: "emergency", title: "Emergency", text: rest.join(" ") });
      } else {
        for (const line of el.textContent.split("\n").map((l) => l.trim()).filter(Boolean)) {
          callouts.push({ tone: tone(line), text: line });
        }
      }
      el.remove();
    }
  }
  // Group each h3 with what follows it (until the next h3 or h2) into a card; a leading number becomes a badge.
  for (const h3 of [...root.querySelectorAll("h3")]) {
    const card = doc.createElement("div");
    card.className = "card";
    h3.before(card);
    let next = h3;
    const parts = [];
    while (next && !(next !== h3 && /^H[23]$/.test(next.tagName))) {
      parts.push(next);
      next = next.nextElementSibling;
    }
    parts.forEach((p) => card.appendChild(p));
    const m = h3.textContent.match(/^(\d+)\.\s+(.*)$/);
    if (m) h3.innerHTML = `<span class="rank">${esc(m[1])}</span><span>${esc(m[2])}</span>`;
    if (/red flag|must rule out/i.test(card.textContent.slice(0, 200))) card.classList.add("red-flag");
  }
  // Reference sections in a smaller type.
  for (const h2 of root.querySelectorAll("h2")) {
    if (/^(Bibliography|Research log|Footnotes)/.test(h2.textContent.trim())) {
      const wrap = doc.createElement("div");
      wrap.className = `small-section${/^Bibliography/.test(h2.textContent.trim()) ? " biblio" : ""}`;
      h2.before(wrap);
      let next = h2;
      const parts = [];
      while (next && !(next !== h2 && next.tagName === "H2")) {
        parts.push(next);
        next = next.nextElementSibling;
      }
      parts.forEach((p) => wrap.appendChild(p));
    }
  }
  return { body: root.innerHTML, callouts, disclaimer };
}

function cover(inv, report, version, callouts, disclaimer) {
  const u = inv.usage ?? {};
  const level = report?.data?.level;
  const outcome = inv.outcome;
  const chips = [
    outcome && [human(outcome), outcome === "findings" ? "ok" : outcome === "safety_stop" ? "bad" : "warn"],
    level && [`${human(level)} report`, ""],
    inv.safety_level && inv.safety_level !== "none" &&
      [`safety: ${human(inv.safety_level)}`, inv.safety_level === "emergency" ? "bad" : inv.safety_level === "urgent" ? "warn" : ""],
    inv.synthetic && ["synthetic case", ""],
    inv.profile && [`profile: ${inv.profile}`, ""],
  ].filter(Boolean);
  const date = new Date(report?.created_at || Date.now()).toLocaleDateString(undefined, { year: "numeric", month: "long", day: "numeric" });
  const figures = [
    [u.papers_read ?? "–", "Papers read"],
    [tokens(u.tokens), inv.limits?.max_tokens ? `Tokens of ${tokens(inv.limits.max_tokens)}` : "Tokens"],
    [inv.round ?? 1, (inv.round ?? 1) === 1 ? "Research round" : "Research rounds"],
    [u.cost != null ? `$${Number(u.cost).toFixed(2)}` : "–", "Cost at list price"],
  ];
  return `
    <header class="cover">
      <div class="stripe"></div>
      <div class="brand"><span class="mark"></span><b>Helix</b> · Research report</div>
      <h1 class="title">${esc(inv.title || `Investigation ${inv.id}`)}</h1>
      <div class="meta">Investigation ${esc(inv.id)} · Version ${esc(version)} · ${esc(date)}</div>
      <div class="chips">${chips.map(([t, c]) => `<span class="chip ${c}">${esc(t)}</span>`).join("")}</div>
      <div class="figures">${figures.map(([n, l]) => `<div class="figure"><div class="n">${esc(n)}</div><div class="l">${esc(l)}</div></div>`).join("")}</div>
      ${callouts.length ? `<div class="callouts">${callouts.map((c) => c.tone === "emergency"
        ? `<div class="callout emergency"><strong>Emergency</strong>${esc(c.text)}</div>`
        : `<div class="callout ${c.tone}">${esc(c.text)}</div>`).join("")}</div>` : ""}
      ${disclaimer ? `<p class="disclaimer">${esc(disclaimer)}</p>` : ""}
    </header>`;
}

export function downloadReportPdf({ html, inv, report, version }) {
  const { body, callouts, disclaimer } = reshape(html);
  const title = `Helix report – ${inv.title || `investigation ${inv.id}`} – v${version}`;
  const frame = document.createElement("iframe");
  Object.assign(frame.style, { position: "fixed", right: "0", bottom: "0", width: "0", height: "0", border: "0" });
  document.body.appendChild(frame);
  const doc = frame.contentDocument;
  doc.open();
  doc.write(`<!doctype html><html lang="en"><head><meta charset="utf-8"><title>${esc(title)}</title><style>${CSS}</style></head>` +
            `<body>${cover(inv, report, version, callouts, disclaimer)}<main class="doc">${body}</main></body></html>`);
  doc.close();
  const win = frame.contentWindow;
  win.addEventListener("afterprint", () => setTimeout(() => frame.remove(), 0));
  setTimeout(() => { win.focus(); win.print(); }, 150);
}

// For checking the layout without the print dialog: the same document as a string.
export function reportDocument({ html, inv, report, version }) {
  const { body, callouts, disclaimer } = reshape(html);
  return `<!doctype html><html lang="en"><head><meta charset="utf-8"><style>${CSS}</style></head>` +
         `<body>${cover(inv, report, version, callouts, disclaimer)}<main class="doc">${body}</main></body></html>`;
}
