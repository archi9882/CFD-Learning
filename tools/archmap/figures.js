// The three figures as SVG, top to bottom for a 360 px wide screen.
// Style: journal figure (thin lines, panel labels, Okabe-Ito colours) and architecture diagram
// (titled nested groups, right-angle connectors, numbered steps).
const W = 360;
const svg = (h, body) => `<svg viewBox="0 0 ${W} ${h}" role="img"><defs>
  <marker id="tip" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="8" markerHeight="8" markerUnits="userSpaceOnUse" orient="auto"><path d="M0 0L8 4L0 8z"/></marker></defs>${body}</svg>`;
const text = (x, y, s, cls = "") => `<text x="${x}" y="${y}" class="${cls}">${esc(s)}</text>`;
const rect = (x, y, w, h, cls = "", extra = "") => `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="3" class="${cls}" ${extra}/>`;
const wire = (d, cls = "") => `<path d="${d}" class="wire ${cls}" marker-end="url(#tip)"/>`;
const tap = (attr, body) => `<g ${attr} tabindex="0">${body}</g>`;
// Wrap by width: a CJK character counts 1, other characters 0.55.
function wrap(s, max) {
  const lines = [""]; let n = 0;
  for (const word of String(s).match(/[\x21-\x7e]+ ?|./g) || []) {
    const w = [...word].reduce((a, c) => a + (c.charCodeAt(0) > 0x2e80 ? 1 : 0.55), 0);
    if (n + w > max && n) { lines.push(""); n = 0; }
    lines[lines.length - 1] += word; n += w;
  }
  return lines;
}
const para = (x, y, s, max, cls = "", gap = 15) => wrap(s, max).map((l, i) => text(x, y + i * gap, l, cls)).join("");
const shade = id => `style="--c:var(--${id})"`;

// (a) Layers as nested groups. event.py is one bar from the site group to the observation group.
function archFigure() {
  const block = (m, x, y, w) => tap(`data-mod="${m}"`, rect(x, y, w, 24, "block") + text(x + w / 2, y + 16, m, "mono mid"));
  const group = (id, y, w, h, body) => {
    const n = errorsOf(id).length;
    return `<g ${shade(id)}>${rect(8, y, w, h, "group", `id="L-${id}"`)}${tap(`data-layer="${id}"`,
      rect(8, y, 168, 22, "tab") + text(16, y + 15, L[id].name, "head"))}
      ${n ? text(w - 4, y + 15, `✕ ${n}`, "bad end") : ""}${body}</g>`;
  };
  const flow = (id, y1, y2) => wire(`M150 ${y1}V${y2}`) + text(158, (y1 + y2) / 2 + 4, Object.values(L[id].feeds)[0], "small");
  const data = L.data.files.map((f, i) => tap(`data-layer="data"`, rect(16 + i * 113, 30, 105, 24, "block") + text(68 + i * 113, 46, f.split("/").filter(Boolean).pop() + (f.endsWith("/") ? "/" : ""), "mono mid"))).join("");
  const checks = L.verif.modules.map((m, i) => block(m, 22 + (i % 2) * 128, 298 + Math.floor(i / 2) * 29, 122)).join("");
  return svg(626,
    group("data", 6, 344, 56, data) + flow("data", 62, 92) +
    group("site", 92, 344, 66, block("catchment", 16, 122, 128) + block("bridges", 152, 122, 128)) + flow("site", 158, 192) +
    group("core", 192, 276, 232, block("swe2d", 16, 222, 122) + block("swe2d_numba", 150, 222, 126) +
      `<g ${shade("verif")}>${rect(16, 272, 260, 144, "group dash", 'id="L-verif"')}${tap('data-layer="verif"', text(24, 290, L.verif.name, "head"))}${checks}</g>` +
      wire("M77 272V248", "dash")) +
    flow("core", 424, 460) +
    group("obs", 460, 344, 66, block("metrics", 152, 490, 128)) +
    flow("obs", 526, 560) + group("cal", 560, 344, 60, block("calval", 16, 588, 128)) +
    tap('data-mod="event"', rect(292, 122, 52, 392, "bar") + `<text transform="translate(322 318) rotate(90)" class="mono mid">event.py（跨層，呼叫核心）</text>`) +
    wire("M292 234H278", "dash"));
}

// (b) One event run as a numbered flow. The time step of the solver is a loop inside its node.
function flowFigure() {
  let y = 14, body = "";
  spec.flow.forEach((s, i) => {
    const inner = (s.inner || []).map(x => wrap(x, 22));
    const h = 44 + (inner.length ? inner.reduce((a, l) => a + l.length * 14 + 8, 16) : 0);
    let node = rect(30, y, 300, h, "block", `id="L-step${i}"`) + text(42, y + 18, s.title, "head") + text(42, y + 34, s.fn, "mono");
    node += `<circle cx="30" cy="${y}" r="11" class="num"/>${text(30, y + 4, i + 1, "numtext mid")}`;
    let cy = y + 48;
    inner.forEach((lines, k) => {
      node += rect(62, cy, 260, lines.length * 14 + 4, "block") + lines.map((l, j) => text(68, cy + 13 + j * 14, l, "small ink")).join("");
      if (k < inner.length - 1) node += `<path d="M192 ${cy + lines.length * 14 + 4}v4" class="wire"/>`;
      cy += lines.length * 14 + 8;
    });
    if (inner.length) node += wire(`M62 ${cy - 14}H50V${y + 58}H62`) + `<text transform="translate(45 ${y + h / 2 + 30}) rotate(-90)" class="small mid">每個時間步，直到 t_end</text>`;
    body += `<g ${shade(s.layer)}>${tap(`data-step="${i}"`, node)}</g>`;
    y += h;
    if (i < spec.flow.length - 1) {
      body += wire(`M60 ${y}V${y + 34}`) + para(70, y + 15, s.edge, 24, "small", 13);
      y += 34;
    }
  });
  return svg(y + 6, body);
}

// (c) One decision: diamond = question, branches = options, red dashed line = reverse condition.
function decisionFigure(d) {
  const n = d.options.length, w = n === 1 ? 200 : (W - 16 - (n - 1) * 8) / n;
  const xs = d.options.map((_, i) => n === 1 ? 80 : 8 + i * (w + 8));
  let body = `<path d="M180 4L340 34L180 64L20 34z" class="group"/>` + text(180, 39, d.q, "head mid") + `<path d="M180 64V76" class="wire"/>`;
  d.options.forEach((o, i) => {
    const c = xs[i] + w / 2, on = i === d.chosen, lines = wrap(o, w / 13);
    body += wire(`M180 76H${c}V92`, on ? "on" : "off") + rect(xs[i], 92, w, 38, on ? "block on" : "block off") +
      lines.map((l, j) => text(c, (lines.length > 1 ? 108 : 116) + j * 14, l, on ? "mid strong" : "mid small")).join("");
  });
  const c = xs[d.chosen] + w / 2, back = c < 180 ? 8 : 352;
  const why = wrap(`推翻：${d.reverse || "尚未寫"}${d.proposed ? "（Claude 提議，未驗證）" : ""}`, 25);
  if (d.reverse) body += wire(`M${c} 130V140H${back}V34H${back < 180 ? 20 : 340}`, "reverse");
  body += why.map((l, i) => text(180, 156 + i * 14, l, d.reverse ? "bad mid" : "small mid")).join("");
  return svg(146 + why.length * 14 + 6, body);
}
