// @ts-nocheck
// Browser side of the Stats pages: reads the counts the build wrote into #stats-data, adds up the
// picked years, and draws each <figure data-chart> as SVG. Every chart's title, note and source are
// inside its SVG, so "Download PNG" saves a picture that stands on its own.

const FONT = "Helvetica Neue, Helvetica, Arial, sans-serif";
const INK = "#1a1a1a", MUTED = "#5f5f5f", LINE = "#E6E1E4";
const COLORS = ["#6A1A49", "#D77A32", "#528F6C", "#A74F39"]; // policy, routine, hearings, ceremonial (the site's group colors)
const W = 900;
let D;

const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const fmt = (n) => n.toLocaleString("en-US");
const pct = (a, b) => (b ? Math.round((100 * a) / b) : 0) + "%";
const short = (n) => n.replace(/^Katherine Gilmore/, "K. Gilmore");

export function period(v) {
  const [k, x] = v.split(":");
  if (k === "y") return { value: v, label: x, years: [+x], kind: "year" };
  const [a, b] = x.split("-").map(Number);
  const ys = []; for (let y = a; y <= Math.min(b, D.last); y++) ys.push(y);
  return { value: v, label: `${a}–${b} term`, years: ys, kind: "term", partial: b > D.last };
}
function sumYears(ys) {
  const t = { g: [0, 0, 0, 0], passed: 0, law: 0, rc: 0, split: 0 };
  for (const y of ys) { const r = D.years[y]; if (!r) continue; r.g.forEach((n, i) => (t.g[i] += n)); for (const k of ["passed", "law", "rc", "split"]) t[k] += r[k]; }
  return t;
}
function members(ys) {
  const out = [];
  for (const [m, byY] of Object.entries(D.per)) {
    const r = { id: m, name: D.names[m], g: [0, 0, 0, 0], pf: 0, pp: 0, no: 0, votes: 0 };
    for (const y of ys) { const x = byY[y]; if (!x) continue; x.g.forEach((n, i) => (r.g[i] += n)); r.pf += x.pf; r.pp += x.pp; r.no += x.no; r.votes += x.votes; }
    r.total = r.g.reduce((a, b) => a + b, 0);
    if (r.total || r.votes) out.push(r);
  }
  return out;
}

// ---- SVG pieces
const text = (x, y, s, o = {}) => `<text x="${x}" y="${y}" font-family="${FONT}" font-size="${o.size || 13}" fill="${o.fill || INK}"${o.weight ? ` font-weight="${o.weight}"` : ""}${o.anchor ? ` text-anchor="${o.anchor}"` : ""}>${esc(s)}</text>`;
const rect = (x, y, w, h, fill) => (w > 0 && h > 0 ? `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${w.toFixed(1)}" height="${h.toFixed(1)}" fill="${fill}"/>` : "");
// Bars get a 4px rounded cap on the data end only; the baseline end stays square.
const hbarEnd = (x, y, w, h, fill) => { if (w <= 0) return ""; const r = Math.min(4, w, h / 2); return `<path d="M${x},${y}h${w - r}a${r},${r} 0 0 1 ${r},${r}v${h - 2 * r}a${r},${r} 0 0 1 -${r},${r}h-${w - r}z" fill="${fill}"/>`; };
const vbarEnd = (x, y, w, h, fill) => { if (h <= 0) return ""; const r = Math.min(4, h, w / 2); return `<path d="M${x},${y + h}v-${h - r}a${r},${r} 0 0 1 ${r},-${r}h${w - 2 * r}a${r},${r} 0 0 1 ${r},${r}v${h - r}z" fill="${fill}"/>`; };
function frame(title, sub, h, body, note) {
  const foot = `Source: Philadelphia City Council records via Legistar · CPUF open data${note ? " · " + note : ""}`;
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${h + 96}" width="100%" role="img" aria-label="${esc(title)}"><rect width="${W}" height="${h + 96}" fill="#fff"/>` +
    text(0, 26, title, { size: 22, weight: 700 }) + text(0, 50, sub, { size: 14, fill: MUTED }) +
    `<g transform="translate(0,70)">${body}</g>` + text(0, h + 90, foot, { size: 11, fill: MUTED }) + `</svg>`;
}
const legend = (y) => D.groups.map(([label], i) => `<rect x="${i * 210}" y="${y - 10}" width="12" height="12" rx="2" fill="${COLORS[i]}"/>` + text(i * 210 + 18, y, label, { size: 12.5 })).join("");

// ---- Charts. Each takes the picked period and returns an SVG string.
export const CHARTS = {
  // What was filed, by kind: one panel per kind, one bar per year (a single year also shows the two before it, faded).
  output(p) {
    const ys = p.kind === "year" ? [p.years[0] - 2, p.years[0] - 1, p.years[0]].filter((y) => y >= D.first) : p.years;
    const max = Math.max(1, ...ys.flatMap((y) => (D.years[y] ? D.years[y].g : [0])));
    const pw = W / 4, H = 230, bw = Math.min(46, (pw - 40) / ys.length - 8);
    let body = "";
    D.groups.forEach(([label], i) => {
      const x0 = i * pw;
      body += text(x0, 12, label, { size: 13.5, weight: 700 });
      ys.forEach((y, j) => {
        const n = D.years[y] ? D.years[y].g[i] : 0, h = (n / max) * (H - 70), x = x0 + 6 + j * (bw + 8), top = 30 + (H - 70) - h;
        const faded = p.kind === "year" && y !== p.years[0];
        body += vbarEnd(x, top, bw, h, faded ? COLORS[i] + "66" : COLORS[i]);
        body += text(x + bw / 2, top - 6, fmt(n), { size: 12, anchor: "middle" });
        body += text(x + bw / 2, H - 22, String(y), { size: 12, fill: MUTED, anchor: "middle" });
      });
      body += `<line x1="${x0}" x2="${x0 + pw - 24}" y1="${30 + H - 70}" y2="${30 + H - 70}" stroke="${LINE}"/>`;
    });
    const t = sumYears(p.years), tot = t.g.reduce((a, b) => a + b, 0);
    return frame(`What Council filed, ${p.label}`, `${fmt(tot)} bills and resolutions by all members, by kind. ${pct(t.g[3], tot)} were ceremonial.`, H, body);
  },

  // Every year since 2000, by kind, with the picked years highlighted.
  trend(p) {
    const ys = []; for (let y = D.first; y <= D.last; y++) ys.push(y);
    const max = Math.max(1, ...ys.flatMap((y) => D.years[y].g)), H = 300, ph = (H - 30) / 4 - 14, lw = 210, cw = (W - lw - 10) / ys.length;
    let body = "";
    D.groups.forEach(([label], i) => {
      const y0 = i * (ph + 14);
      body += text(lw - 12, y0 + ph - 4, label, { size: 12.5, anchor: "end" });
      ys.forEach((y, j) => {
        const n = D.years[y].g[i], h = (n / max) * ph, on = p.years.includes(y);
        body += rect(lw + j * cw + 1, y0 + ph - h, cw - 2, h, on ? COLORS[i] : COLORS[i] + "55");
      });
      body += `<line x1="${lw}" x2="${W - 10}" y1="${y0 + ph}" y2="${y0 + ph}" stroke="${LINE}"/>`;
    });
    ys.forEach((y, j) => { if (y % 4 === 0 || y === D.last) body += text(lw + j * cw + cw / 2, H - 4, String(y), { size: 11.5, fill: MUTED, anchor: "middle" }); });
    return frame("What Council files, every year since 2000", `Bills and resolutions filed by kind. ${p.label} is highlighted.`, H, body, D.last + " is the year so far");
  },

  // Who filed what: each member's prime-sponsored items, stacked by kind.
  mix(p) {
    const rows = members(p.years).filter((r) => r.total >= (p.kind === "year" ? 3 : 10)).sort((a, b) => b.total - a.total);
    const max = Math.max(1, ...rows.map((r) => r.total)), lw = 190, bw = W - lw - 60, rh = 24;
    let body = legend(4);
    rows.forEach((r, k) => {
      const y = 22 + k * rh; let x = lw;
      body += text(lw - 10, y + 13, short(r.name), { size: 13, anchor: "end" });
      r.g.forEach((n, i) => { const w = (n / max) * bw; const last = r.g.slice(i + 1).every((m) => !m); body += (last ? hbarEnd : rect)(x, y + 2, Math.max(0, w - 2), rh - 8, COLORS[i]); x += w; });
      body += text(x + 6, y + 13, fmt(r.total), { size: 12, fill: MUTED });
    });
    return frame(`Who filed what, ${p.label}`, "Bills and resolutions each member was prime sponsor of, by kind.", 30 + rows.length * rh, body,
      p.kind === "year" ? "members with 3 or more items" : "members with 10 or more items");
  },

  // Policy bills: filed, and how many passed Council.
  passed(p) {
    const rows = members(p.years).filter((r) => r.pf > 0).sort((a, b) => b.pf - a.pf || b.pp - a.pp);
    const max = Math.max(1, ...rows.map((r) => r.pf)), lw = 190, bw = W - lw - 120, rh = 24;
    let body = `<rect x="0" y="-6" width="12" height="12" rx="2" fill="${COLORS[0]}"/>` + text(18, 4, "Passed Council", { size: 12.5 }) +
      `<rect x="140" y="-6" width="12" height="12" rx="2" fill="${COLORS[0]}40"/>` + text(158, 4, "Not passed (pending, held or died)", { size: 12.5 });
    rows.forEach((r, k) => {
      const y = 22 + k * rh;
      body += text(lw - 10, y + 13, short(r.name), { size: 13, anchor: "end" });
      body += hbarEnd(lw, y + 2, (r.pf / max) * bw, rh - 8, COLORS[0] + "40");
      if (r.pp) body += (r.pp === r.pf ? hbarEnd : rect)(lw, y + 2, (r.pp / max) * bw, rh - 8, COLORS[0]);
      body += text(lw + (r.pf / max) * bw + 6, y + 13, `${r.pp} of ${r.pf}`, { size: 12, fill: MUTED });
    });
    const t = rows.reduce((a, r) => [a[0] + r.pf, a[1] + r.pp], [0, 0]);
    return frame(`Policy bills filed, and how many passed, ${p.label}`, `${fmt(t[1])} of ${fmt(t[0])} policy bills filed in this period have passed Council.${p.partial || p.years.includes(D.last) ? " Bills from this term can still pass." : ""}`, 30 + rows.length * rh, body);
  },

  // "No" votes: how often Council splits, and who votes no.
  nays(p) {
    const t = sumYears(p.years);
    const rows = members(p.years).filter((r) => r.no > 0).sort((a, b) => b.no - a.no);
    const max = Math.max(1, ...rows.map((r) => r.no)), lw = 190, bw = W - lw - 60, rh = 24;
    let body = "";
    rows.forEach((r, k) => {
      const y = k * rh;
      body += text(lw - 10, y + 13, short(r.name), { size: 13, anchor: "end" });
      body += hbarEnd(lw, y + 2, (r.no / max) * bw, rh - 8, "#D77A32");
      body += text(lw + (r.no / max) * bw + 6, y + 13, fmt(r.no), { size: 12, fill: MUTED });
    });
    if (!rows.length) body += text(0, 14, "No member voted no in this period's posted roll calls.", { size: 13, fill: MUTED });
    return frame(`Who votes no, ${p.label}`, `${fmt(t.split)} of ${fmt(t.rc)} roll calls (${pct(t.split, t.rc)}) had at least one "no." "No" votes cast by each member:`, Math.max(24, rows.length * rh), body);
  },
};

export function tiles(p, el) {
  const t = sumYears(p.years), tot = t.g.reduce((a, b) => a + b, 0);
  const T = [[fmt(tot), "bills and resolutions filed"], [fmt(t.g[0]), "policy bills filed"], [fmt(t.passed), "bills passed Council"], [fmt(t.law), "became law"], [`${fmt(t.split)} of ${fmt(t.rc)}`, "roll calls with a “no” vote"]];
  el.innerHTML = T.map(([n, l]) => `<div class="stat"><div class="stat__n">${n}</div><div class="small">${l}</div></div>`).join("");
}

// PNG: draw the chart's SVG onto a canvas at 2x. The SVG uses system fonts, so the image matches the page.
function download(fig, p) {
  const svg = fig.querySelector("svg"), vb = svg.viewBox.baseVal, s = 2;
  const img = new Image();
  img.onload = () => {
    const c = document.createElement("canvas"); c.width = vb.width * s; c.height = vb.height * s;
    const ctx = c.getContext("2d"); ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, c.width, c.height); ctx.drawImage(img, 0, 0, c.width, c.height);
    c.toBlob((b) => {
      const a = document.createElement("a"); a.href = URL.createObjectURL(b);
      a.download = `phl-council-${fig.dataset.chart}-${p.label.replace(/[^0-9a-z]+/gi, "-")}.png`.toLowerCase(); a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    });
  };
  img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(new XMLSerializer().serializeToString(svg));
}

/**
 * Wire a page: `select` holds period values ("y:2026", "t:2024-2027"); toValue maps a select value to one.
 * The period is kept in the URL hash, so a view can be linked and the Stats tabs carry it along.
 */
export function mount({ select, toValue = (v) => v, fromHash = (h) => h }) {
  D = JSON.parse(document.getElementById("stats-data").textContent);
  const sel = document.getElementById(select);
  const want = fromHash(location.hash.slice(1));
  if (want && [...sel.options].some((o) => o.value === want)) sel.value = want;
  let cur;
  const tilesEl = document.getElementById("tiles");
  function draw() {
    cur = period(toValue(sel.value));
    if (tilesEl) tiles(cur, tilesEl);
    for (const f of document.querySelectorAll("figure[data-chart]")) f.querySelector(".svg").innerHTML = CHARTS[f.dataset.chart](cur);
    history.replaceState(null, "", "#" + cur.value);
    for (const a of document.querySelectorAll("a[data-keep-period]")) a.hash = cur.value;
  }
  sel.addEventListener("change", draw);
  for (const f of document.querySelectorAll("figure[data-chart]")) f.querySelector(".dl")?.addEventListener("click", () => download(f, cur));
  // A change event, not a direct draw: other scripts on the page that follow the same select redraw too.
  sel.dispatchEvent(new Event("change"));
}
