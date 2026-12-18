// @ts-nocheck
// Browser side of the Stats pages: reads the counts the build wrote into #stats-data, adds up the
// picked years, and draws each <figure data-chart> as SVG. Every chart's title, note and source are
// inside its SVG, so "Download PNG" saves a picture that stands on its own.

import SR_MARK from "../../public/second-reading-mark.svg?raw";
import CPUF_MARK from "../../public/cpuf-logomark-color.svg?raw";
const FONT = "Helvetica Neue, Helvetica, Arial, sans-serif";
const INK = "#1a1a1a", MUTED = "#5f5f5f", LINE = "#E6E1E4";
const COLORS = ["#8A2860", "#14A3A0", "#D77A32", "#91CFA7", "#3D6FA8"]; // policy, zoning, routine, hearings, ceremonial: same as OUTPUT_GROUPS in data.ts
const ON = ["#fff", "#fff", "#000", "#000", "#fff"]; // label ink on each group color
const W = 900;
let D, V;
/** Page settings a chart may read (the Members page's share/count switch). */
export const state = { mode: "share", sort: "policy", subject: "" };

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
  const t = { g: [0, 0, 0, 0, 0], passed: 0, law: 0, rc: 0, split: 0 };
  for (const y of ys) { const r = D.years[y]; if (!r) continue; r.g.forEach((n, i) => (t.g[i] += n)); for (const k of ["passed", "law", "rc", "split"]) t[k] += r[k]; }
  return t;
}
function members(ys) {
  const out = [];
  for (const [m, byY] of Object.entries(D.per)) {
    const r = { id: m, name: D.names[m], g: [0, 0, 0, 0, 0], pf: 0, pp: 0, fl: [0, 0, 0, 0, 0, 0], no: 0, votes: 0 };
    for (const y of ys) { const x = byY[y]; if (!x) continue; x.g.forEach((n, i) => (r.g[i] += n)); r.pf += x.pf; r.pp += x.pp; (x.fl ?? []).forEach((n, i) => (r.fl[i] += n)); r.no += x.no; r.votes += x.votes; }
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
// The two marks are inlined, not linked, so a downloaded PNG keeps them.
const mark = (svg, x, y, hgt) => {
  const [, , vw, vh] = (/viewBox="([^"]+)"/.exec(svg)?.[1] ?? "0 0 1 1").split(/[\s,]+/).map(Number);
  return svg.replace(/\sid="[^"]*"/, "").replace(/^[\s\S]*?<svg\b/, `<svg x="${x}" y="${y}" width="${((hgt * vw) / vh).toFixed(1)}" height="${hgt}"`).replace(/<!--[\s\S]*?-->/g, "");
};
function frame(title, sub, h, body, note) {
  const foot = `Source: Philadelphia City Council records via Legistar · CPUF open data${note ? " · " + note : ""}`;
  // Sign-off row: the site's mark and name at left, CPUF's map logomark at right.
  const y = h + 104;
  const sign = `<line x1="0" x2="${W}" y1="${y}" y2="${y}" stroke="${LINE}"/>` +
    mark(SR_MARK, 0, y + 9, 28) + text(30, y + 28, "Second Reading", { size: 14, weight: 700 }) +
    text(146, y + 28, "the Philadelphia City Council record", { size: 12, fill: MUTED }) +
    text(W - 44, y + 28, `${location.host}${D.base}/stats/`, { size: 12, fill: MUTED, anchor: "end" }) +
    mark(CPUF_MARK, W - 32, y + 10, 26);
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${y + 40}" width="100%" role="img" aria-label="${esc(title)}"><rect width="${W}" height="${y + 40}" fill="#fff"/>` +
    text(0, 26, title, { size: 22, weight: 700 }) + text(0, 50, sub, { size: 14, fill: MUTED }) +
    `<g transform="translate(0,70)">${body}</g>` + text(0, h + 90, foot, { size: 11, fill: MUTED }) + sign + `</svg>`;
}
const nameLink = (id, x, y, s, o = {}) => `<a href="${D.base}/members/${id}/">${text(x, y, s, o)}</a>`;
// Legend items sit side by side, each as wide as its label (about 6.6px a character at 12.5px).
const legend = (y) => { let x = 0; return D.groups.map(([label], i) => { const at = x; x += 18 + label.length * 6.6 + 22; return `<rect x="${at}" y="${y - 10}" width="12" height="12" rx="2" fill="${COLORS[i]}"/>` + text(at + 18, y, label, { size: 12.5 }); }).join(""); };

// ---- Charts. Each takes the picked period and returns an SVG string.
export const CHARTS = {
  // What was filed, by kind: one panel per kind, one bar per year (a single year also shows the two before it, faded).
  output(p) {
    const ys = p.kind === "year" ? [p.years[0] - 2, p.years[0] - 1, p.years[0]].filter((y) => y >= D.first) : p.years;
    const max = Math.max(1, ...ys.flatMap((y) => (D.years[y] ? D.years[y].g : [0])));
    const pw = W / D.groups.length, H = 230, bw = Math.min(46, (pw - 40) / ys.length - 8);
    let body = "";
    D.groups.forEach(([label], i) => {
      const x0 = i * pw;
      body += text(x0, 12, label.replace(/ business$/, ""), { size: 13, weight: 700 });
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
    return frame(`What Council filed, ${p.label}`, `${fmt(tot)} bills and resolutions by all members, by kind. ${pct(t.g[4], tot)} were ceremonial.`, H, body);
  },

  // Every year since 2000, by kind, with the picked years highlighted.
  trend(p) {
    const ys = []; for (let y = D.first; y <= D.last; y++) ys.push(y);
    const max = Math.max(1, ...ys.flatMap((y) => D.years[y].g)), H = 360, ph = (H - 30) / D.groups.length - 14, lw = 210, cw = (W - lw - 10) / ys.length;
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

  // Who filed what: each member's prime-sponsored items by kind, as shares (sorted by how much is policy) or counts.
  mix(p) {
    const share = state.mode === "share";
    // Sort: a group's share (policy, zoning, routine, hearing, ceremonial), most items, or name.
    const sh = (i) => D.groups[i][0].split(/ &| bills| map/)[0].toLowerCase(); // "policy", "zoning", "routine", "hearings", "ceremonial"
    const gi = ["policy", "zoning", "routine", "hearing", "ceremonial"].indexOf(state.sort);
    const rows = members(p.years).filter((r) => r.total >= (p.kind === "year" ? 3 : 10))
      .sort((a, b) => state.sort === "name" ? a.name.localeCompare(b.name)
        : (gi >= 0 ? b.g[gi] / b.total - a.g[gi] / a.total : 0) || b.total - a.total);
    const max = Math.max(1, ...rows.map((r) => r.total)), lw = 190, bw = W - lw - 60, rh = 24;
    let body = legend(4);
    rows.forEach((r, k) => {
      const y = 22 + k * rh; let x = lw;
      body += nameLink(r.id, lw - 10, y + 13, short(r.name), { size: 13, anchor: "end" });
      r.g.forEach((n, i) => {
        const w = (n / (share ? r.total : max)) * bw, last = r.g.slice(i + 1).every((m) => !m);
        body += (last ? hbarEnd : rect)(x, y + 2, Math.max(0, w - 2), rh - 8, COLORS[i]);
        if (share && w > 44) body += text(x + w / 2 - 1, y + 13, pct(n, r.total), { size: 11, fill: ON[i], anchor: "middle" });
        x += w;
      });
      body += text((share ? lw + bw : x) + 6, y + 13, fmt(r.total), { size: 12, fill: MUTED });
    });
    const t = rows.reduce((a, r) => (r.g.forEach((n, i) => (a[i] += n)), a), D.groups.map(() => 0)), all = t.reduce((a, b) => a + b, 0);
    return frame(`What members file, ${p.label}`, `Items by kind${share ? ", as shares" : ""}, sorted by ${gi >= 0 ? `${sh(gi)} share` : state.sort === "name" ? "name" : "most items"}. All members: ${D.groups.map((_, i) => `${pct(t[i], all)} ${sh(i)}`).join(", ")}.`,
      30 + rows.length * rh, body, p.kind === "year" ? "members with 3 or more items" : "members with 10 or more items");
  },

  // Subjects: each member's policy bills and routine business by subject area; darker = more of that member's work.
  subjects(p) {
    const rows = members(p.years).map((r) => {
      const a = {}; let tot = 0;
      for (const y of p.years) for (const [k, n] of Object.entries(D.per[r.id]?.[y]?.a ?? {})) { a[k] = (a[k] ?? 0) + n; tot += n; }
      return { ...r, a, at: tot };
    }).filter((r) => r.at >= (p.kind === "year" ? 2 : 5)).sort((x, y) => x.name.localeCompare(y.name));
    const lw = 190, cols = D.areas.length, cw = (W - lw - 150) / cols, rh = 24, head = 130;
    let body = "";
    D.areas.forEach(([, name], j) => {
      const x = lw + j * cw + cw / 2;
      body += `<text transform="translate(${x + 4},${head - 8}) rotate(-45)" font-family="${FONT}" font-size="11.5" fill="${INK}">${esc(name)}</text>`;
    });
    body += text(lw + cols * cw + 30, head - 8, "Bills", { size: 11.5, weight: 700, anchor: "middle" });
    rows.forEach((r, i) => {
      const y = head + i * rh;
      body += nameLink(r.id, lw - 10, y + 16, short(r.name), { size: 13, anchor: "end" });
      D.areas.forEach(([id, name], j) => {
        const n = r.a[id] ?? 0, s2 = n / r.at, x = lw + j * cw;
        body += `<g>${n ? `<title>${esc(`${r.name}, ${name}: ${n} bills, ${pct(n, r.at)} of theirs`)}</title>` : ""}<rect x="${x + 1}" y="${y + 1}" width="${cw - 2}" height="${rh - 2}" fill="${n ? `rgba(106,26,73,${(0.08 + 0.92 * s2).toFixed(2)})` : "#F6F3F5"}"/>`;
        if (n) body += text(x + cw / 2, y + 16, String(n), { size: 11.5, fill: s2 > 0.35 ? "#fff" : INK, anchor: "middle" });
        body += "</g>";
      });
      body += text(lw + cols * cw + 30, y + 16, String(r.at), { size: 12, weight: 700, anchor: "middle" });
    });
    return frame(`Which subjects members' bills cover, ${p.label}`, "Policy bills and routine business by subject. Darker means more of that member's own work.", head + rows.length * rh, body,
      p.kind === "year" ? "members with 2 or more such bills" : "members with 5 or more such bills");
  },

  // Policy bills: filed, and how many passed Council.
  passed(p) {
    const rows = members(p.years).filter((r) => r.pf > 0).sort((a, b) => b.pf - a.pf || b.pp - a.pp);
    const max = Math.max(1, ...rows.map((r) => r.pf)), lw = 190, bw = W - lw - 120, rh = 24;
    let body = `<rect x="0" y="-6" width="12" height="12" rx="2" fill="${COLORS[0]}"/>` + text(18, 4, "Passed Council", { size: 12.5 }) +
      `<rect x="140" y="-6" width="12" height="12" rx="2" fill="${COLORS[0]}40"/>` + text(158, 4, "Not passed (pending, held or died)", { size: 12.5 });
    rows.forEach((r, k) => {
      const y = 22 + k * rh;
      body += nameLink(r.id, lw - 10, y + 13, short(r.name), { size: 13, anchor: "end" });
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


// ---------------------------------------------------------------- How bills move (policy bills)
const FLOWK = [["Became law", "#6A1A49", "#fff"], ["Passed Council, not law", "#A74F39", "#fff"], ["Reported out, never passed", "#D77A32", "#000"],
  ["Heard in committee only", "#FBB571", "#000"], ["Sent to committee, never heard", "#CFC7CC", "#000"], ["Never sent to committee", "#7D7379", "#fff"]];
const NEVER_SENT = "Introduced but never sent to a committee, so no committee could hold a hearing. Sending a bill to committee is the Council President's call.";
function flowSum(ys) {
  const f = [0, 0, 0, 0, 0, 0], days = [];
  for (const y of ys) { const r = D.flow[y]; if (!r) continue; r.f.forEach((n, i) => (f[i] += n)); days.push(...r.days); }
  days.sort((a, b) => a - b);
  return { f, days, n: f.reduce((a, b) => a + b, 0) };
}
const median = (xs) => (xs.length ? (xs.length % 2 ? xs[(xs.length - 1) / 2] : (xs[xs.length / 2 - 1] + xs[xs.length / 2]) / 2) : null);
const weeks = (d) => `${Math.round(d / 7)} weeks`;
const allTerms = () => { const t = []; for (let s = D.first; s <= D.last; s += 4) t.push(period(`t:${s}-${s + 3}`)); return t.reverse(); };
const open = (p) => p.partial || p.years.includes(D.last) || p.years.includes(D.last - 1);
Object.assign(CHARTS, {
  // What became of policy bills: the picked period, then every term since 2000 for comparison.
  fate(p) {
    const rows = [p, ...allTerms().filter((t) => t.value !== p.value)];
    const lw = 170, bw = W - lw - 60, rh = 30;
    let body = FLOWK.map(([l, c], i) => `<g>${i === 5 ? `<title>${esc(NEVER_SENT)}</title>` : ""}<rect x="${(i % 3) * 250}" y="${Math.floor(i / 3) * 20 - 10}" width="12" height="12" rx="2" fill="${c}"/>` + text((i % 3) * 250 + 18, Math.floor(i / 3) * 20, l, { size: 12.5 }) + "</g>").join("");
    const top = 42;
    rows.forEach((r, k) => {
      const { f, n } = flowSum(r.years), y = top + k * rh + (k ? 14 : 0);
      body += text(lw - 10, y + 15, r.label.replace(" term", ""), { size: 13, anchor: "end", weight: k ? 400 : 700 });
      if (k === 1) body += text(0, y - 6, "Every term since 2000", { size: 11.5, fill: MUTED });
      let x = lw;
      f.forEach((v, i) => {
        const w = n ? (v / n) * bw : 0;
        body += `<g><title>${esc(`${r.label}: ${FLOWK[i][0].toLowerCase()}, ${v} of ${n} policy bills (${pct(v, n)})${i === 5 ? ". " + NEVER_SENT : ""}`)}</title>${(i === 5 || f.slice(i + 1).every((m) => !m) ? hbarEnd : rect)(x, y + 3, Math.max(0, w - 2), rh - 10, FLOWK[i][1])}</g>`;
        if (w > 36) body += text(x + w / 2 - 1, y + 15, pct(v, n), { size: 11, fill: FLOWK[i][2], anchor: "middle" });
        x += w;
      });
      body += text(lw + bw + 6, y + 15, fmt(n), { size: 12, fill: MUTED });
    });
    const { f, n } = flowSum(p.years), died = f[2] + f[3] + f[4] + f[5];
    return frame(`What became of policy bills, ${p.label}`, `${pct(f[0] + f[1], n)} passed Council. Of the rest, ${pct(f[4] + f[5], died)} never got a hearing; ${fmt(f[5])} ${f[5] === 1 ? "was" : "were"} never sent to committee.`,
      top + rows.length * rh + 14, body, `by year filed · policy bills only${open(p) ? " · recent bills can still move" : ""}`);
  },
  // How long passing takes: days from introduction to passing Council, bucketed.
  speed(p) {
    const B = [[28, "4 weeks or less"], [56, "5–8 weeks"], [91, "9–13 weeks"], [182, "3–6 months"], [365, "6–12 months"], [Infinity, "over a year"]];
    const { days } = flowSum(p.years), all = flowSum(Object.keys(D.flow).map(Number)).days;
    const cnt = B.map(() => 0); for (const d of days) cnt[B.findIndex(([m]) => d <= m)]++;
    const max = Math.max(1, ...cnt), H = 220, cw = W / B.length;
    let body = "";
    B.forEach(([, l], i) => {
      const h = (cnt[i] / max) * (H - 50), x = i * cw + 14;
      body += `<g><title>${esc(`${l}: ${cnt[i]} bills (${pct(cnt[i], days.length)})`)}</title>${vbarEnd(x, H - 30 - h, cw - 28, h, COLORS[0])}</g>`;
      body += text(x + (cw - 28) / 2, H - 36 - h, `${cnt[i]}`, { size: 12, anchor: "middle" });
      body += text(x + (cw - 28) / 2, H - 12, l, { size: 12, fill: MUTED, anchor: "middle" });
    });
    body += `<line x1="0" x2="${W}" y1="${H - 30}" y2="${H - 30}" stroke="${LINE}"/>`;
    const m = median(days), ma = median(all);
    return frame(`How long it takes to pass a policy bill, ${p.label}`, days.length ? `From introduction to passing Council. Half took ${weeks(m)} or less${ma ? ` (since 2000: ${weeks(ma)})` : ""}.` : "No policy bills from this period have passed yet.", H, body, `${fmt(days.length)} bills that passed`);
  },

  // Hearings: each member's policy bills that passed, that were heard but didn't pass, and that never got a hearing.
  hearings(p) {
    const min = p.kind === "year" ? 3 : 8;
    // From each bill's place in the flow: passed, heard but not passed, sent but never heard, never sent.
    const rows = members(p.years).map((r) => { const f = r.fl; return { ...r, n: f.reduce((a, b) => a + b, 0), ps: f[0] + f[1], hd: f[2] + f[3], nh: f[4], nu: f[5] }; })
      .filter((r) => r.n >= min).sort((a, b) => (b.nh + b.nu) / b.n - (a.nh + a.nu) / a.n || b.nu - a.nu || b.n - a.n);
    // Bars are drawn to scale by how many policy bills a member filed, so 8 bills and 152 bills don't look alike.
    const max = Math.max(1, ...rows.map((r) => r.n)), lw = 190, bw = W - lw - 230, rh = 24, cols = [FLOWK[0][1], FLOWK[3][1], FLOWK[4][1], FLOWK[5][1]];
    let body = [["Passed Council", cols[0]], ["Heard, not passed", cols[1]], ["Sent to committee, never heard", cols[2]], ["Never sent to committee", cols[3]]]
      .map(([l, c], i) => `<g>${i === 3 ? `<title>${esc(NEVER_SENT)}</title>` : ""}<rect x="${i * 200}" y="-6" width="12" height="12" rx="2" fill="${c}"/>` + text(i * 200 + 18, 4, l, { size: 12.5 }) + "</g>").join("");
    rows.forEach((r, k) => {
      const y = 22 + k * rh, parts = [r.ps, r.hd, r.nh, r.nu];
      body += nameLink(r.id, lw - 10, y + 13, short(r.name), { size: 13, anchor: "end" });
      let x = lw;
      parts.forEach((v, i) => { const w = (v / max) * bw; body += (parts.slice(i + 1).every((m) => !m) ? hbarEnd : rect)(x, y + 2, Math.max(0, w - (i < 3 && parts.slice(i + 1).some((m) => m) ? 2 : 0)), rh - 8, cols[i]); x += w; });
      body += `<g><title>${esc(`${r.name}: ${r.n} policy bills; ${r.ps} passed Council, ${r.nh} sent to committee and never heard, ${r.nu} never sent to committee`)}</title><rect x="${lw}" y="${y}" width="${bw}" height="${rh}" fill="transparent"/></g>`;
      body += text(x + 8, y + 13, `${r.nh + r.nu} of ${r.n} never heard (${pct(r.nh + r.nu, r.n)})${r.nu ? `, ${r.nu} never sent` : ""}`, { size: 11.5, fill: MUTED });
    });
    const t = rows.reduce((a, r) => [a[0] + r.n, a[1] + r.nh + r.nu, a[2] + r.nu], [0, 0, 0]);
    return frame(`Whose policy bills get a hearing, ${p.label}`, `Policy bills by prime sponsor, bars to scale, most never heard first. ${pct(t[1], t[0])} never got a hearing; ${fmt(t[2])} ${t[2] === 1 ? "was" : "were"} never sent to committee.`,
      30 + rows.length * rh, body, `members with ${min} or more policy bills${open(p) ? " · recent bills can still be sent and heard" : ""}`);
  },
  // Committees: policy bills referred, how many passed, how many never got a hearing.
  committees(p) {
    const t = {};
    for (const y of p.years) for (const [c, r] of Object.entries(D.comm[y] ?? {})) { const x = (t[c] ??= [0, 0, 0]); r.forEach((n, i) => (x[i] += n)); }
    const min = p.kind === "year" ? 2 : 5;
    const rows = Object.entries(t).filter(([, r]) => r[0] >= min).sort((a, b) => b[1][0] - a[1][0]);
    const max = Math.max(1, ...rows.map(([, r]) => r[0])), lw = 260, bw = W - lw - 210, rh = 26;
    let body = [["Passed Council", FLOWK[0][1]], ["Not passed, had a hearing", FLOWK[3][1]], ["Sent there, never heard", FLOWK[4][1]]]
      .map(([l, c], i) => `<rect x="${i * 220}" y="-6" width="12" height="12" rx="2" fill="${c}"/>` + text(i * 220 + 18, 4, l, { size: 12.5 })).join("");
    rows.forEach(([c, [n, ps, none]], k) => {
      const y = 24 + k * rh, parts = [ps, n - ps - none, none], cols = [FLOWK[0][1], FLOWK[3][1], FLOWK[4][1]];
      body += text(lw - 10, y + 14, c, { size: 13, anchor: "end" });
      let x = lw;
      parts.forEach((v, i) => { const w = (v / max) * bw; body += (parts.slice(i + 1).every((m) => !m) ? hbarEnd : rect)(x, y + 3, Math.max(0, w - (i < 2 ? 2 : 0)), rh - 10, cols[i]); x += w; });
      body += `<g><title>${esc(`${c}: ${n} policy bills referred; ${ps} passed Council, ${none} never got a hearing there`)}</title><rect x="${lw}" y="${y}" width="${bw}" height="${rh}" fill="transparent"/></g>`;
      body += text(x + 6, y + 14, `${ps} of ${n} passed · ${none} never heard`, { size: 11.5, fill: MUTED });
    });
    return frame(`Where policy bills go, by committee, ${p.label}`, "Policy bills by the committee they were referred to.", 30 + rows.length * rh, body, `committees with ${min} or more policy bills`);
  },
});

// ---------------------------------------------------------------- Votes
// Divided decisions come from analysis/divided.py; agreement is worked out here for the picked period the
// same way it does it: among decisions both members cast Yes or No on, the share they voted the same way.
// Divided decisions in the picked period, and on the picked subject if there is one.
const onSubject = (d) => !state.subject || d.a === state.subject;
const decisionsIn = (p) => V.decisions.filter((d) => p.years.includes(+d.d.slice(0, 4)) && onSubject(d));
const subjLabel = () => (state.subject ? `, ${V.areaNames[state.subject].toLowerCase()}` : "");
const minShared = (p) => (p.kind === "year" ? 5 : 10);
function votesStats(p) {
  const ds = decisionsIn(p), mem = {}, pair = {};
  for (const d of ds) {
    const e = Object.entries(d.v), yes = e.filter(([, x]) => x).length, no = e.length - yes;
    const lose = yes === no ? null : yes < no ? 1 : 0;
    for (const [m, x] of e) {
      const r = (mem[m] ??= { id: m, cast: 0, no: 0, losing: 0 });
      r.cast++; if (!x) r.no++; if (lose !== null && x === lose) r.losing++;
    }
    for (let i = 0; i < e.length; i++) for (let j = i + 1; j < e.length; j++) {
      const [a, x] = e[i], [b, y] = e[j], k = a < b ? `${a}|${b}` : `${b}|${a}`;
      const q = (pair[k] ??= { a: a < b ? a : b, b: a < b ? b : a, n: 0, same: 0, bothNo: 0 });
      q.n++; if (x === y) q.same++; if (!x && !y) q.bothNo++;
    }
  }
  for (const q of Object.values(pair)) q.rate = q.same / q.n;
  return { ds, mem, pair };
}
const AGREE = [[0.9, "90% or more", "#6A1A49", "#fff"], [0.75, "75–89%", "#A74F39", "#fff"], [0.6, "60–74%", "#D77A32", "#000"], [0.45, "45–59%", "#FBB571", "#000"], [0, "under 45%", "#FFE587", "#000"]];
const surname = (id) => (D.names[id] ?? id).replace(/,? (Jr\.|Sr\.|III|II)$/, "").split(" ").at(-1);
// Members in an order that puts similar pairs side by side (average-linkage clustering); thin pairs count as the median.
function clusterOrder(ms, score) {
  const sim = new Map(); for (const q of score) { sim.set(`${q.a}|${q.b}`, q.v); sim.set(`${q.b}|${q.a}`, q.v); }
  const known = [...sim.values()].sort((a, b) => a - b), med = known.length ? known[Math.floor(known.length / 2)] : 0;
  const dist = (a, b) => -(sim.get(`${a}|${b}`) ?? med);
  let cl = ms.map((m) => [m]);
  const link = (x, y) => x.reduce((s, a) => s + y.reduce((t, b) => t + dist(a, b), 0), 0) / (x.length * y.length);
  while (cl.length > 1) {
    let best = [0, 1], bd = Infinity;
    for (let i = 0; i < cl.length; i++) for (let j = i + 1; j < cl.length; j++) { const d = link(cl[i], cl[j]); if (d < bd) { bd = d; best = [i, j]; } }
    const [i, j] = best; cl = cl.filter((_, k) => k !== i && k !== j).concat([[...cl[i], ...cl[j]]]);
  }
  return cl[0] ?? [];
}
function grid(title, sub, order, cell, legendBins, note) {
  const C = 38, lw = 150, top = 96, n = order.length;
  let body = "";
  order.forEach((m, i) => {
    body += nameLink(m, lw - 8, top + i * C + C / 2 + 4, surname(m), { size: 12, anchor: "end" });
    body += `<text transform="translate(${lw + i * C + C / 2 + 4},${top - 8}) rotate(-55)" font-family="${FONT}" font-size="12" fill="${INK}">${esc(surname(m))}</text>`;
  });
  order.forEach((a, i) => order.forEach((b, j) => {
    const x = lw + j * C, y = top + i * C, c = a === b ? null : cell(a, b);
    body += `<g>${c?.tip ? `<title>${esc(c.tip)}</title>` : ""}<rect x="${x + 1}" y="${y + 1}" width="${C - 2}" height="${C - 2}" fill="${c?.fill ?? "#fff"}"${!c || c.fill === "#FFFFFF" || c.fill === "#fff" ? ` stroke="${LINE}"` : ""}/>` +
      (c?.label ? text(x + C / 2, y + C / 2 + 4, c.label, { size: 10.5, fill: c.text, anchor: "middle" }) : "") + "</g>";
  }));
  const ly = top + n * C + 26;
  legendBins.forEach(([, label, fill], i) => { body += `<rect x="${(i % 3) * 260}" y="${ly + Math.floor(i / 3) * 20 - 10}" width="12" height="12" rx="2" fill="${fill}" stroke="${LINE}"/>` + text((i % 3) * 260 + 18, ly + Math.floor(i / 3) * 20, label, { size: 12 }); });
  return frame(title, sub, ly + 30, body, note);
}
Object.assign(CHARTS, {
  factions(p) {
    const { mem, pair } = votesStats(p), min = minShared(p);
    const ms = Object.keys(mem).filter((m) => mem[m].cast >= min);
    const ok = Object.values(pair).filter((q) => q.n >= min && ms.includes(q.a) && ms.includes(q.b));
    if (!ok.length) return frame(`Factions${subjLabel()}, ${p.label}`, `Too few divided votes${state.subject ? " on this subject" : ""} in this period to compare pairs. Try a whole term, or all subjects.`, 20, "");
    const order = clusterOrder(ms, ok.map((q) => ({ a: q.a, b: q.b, v: q.rate })));
    return grid(`Factions${subjLabel()}, ${p.label}`, `How often each pair voted the same way on ${decisionsIn(p).length} divided votes${state.subject ? " on this subject" : ""}. Members who vote alike sit together.`, order, (a, b) => {
      const q = pair[a < b ? `${a}|${b}` : `${b}|${a}`];
      if (!q || q.n < min) return { fill: "#FFFFFF", text: "#4a4a4a", label: "", tip: `${D.names[a]} and ${D.names[b]}: only ${q?.n ?? 0} divided votes together, too few to rate` };
      const [, , fill, tx] = AGREE.find(([m]) => q.rate >= m);
      return { fill, text: tx, label: String(Math.round(q.rate * 100)), tip: `${D.names[a]} and ${D.names[b]}: same vote on ${q.same} of ${q.n} divided votes (${Math.round(q.rate * 100)}%), both No on ${q.bothNo}` };
    }, AGREE, `blank: fewer than ${min} shared divided votes · analysis/divided.py`);
  },
  // Dumbbells: for the pairs furthest from chance, the items both signed (filled dot) beside what chance predicts
  // (hollow dot). Two panels, more than chance and less, each with its own axis starting near its smallest value,
  // because what matters is the gap between the dots.
  cosign() {
    const more = V.cos.filter((x) => x.z > 2).sort((p, q) => q.z - p.z).slice(0, 10);
    const less = V.cos.filter((x) => x.z < -2).sort((p, q) => p.z - q.z).slice(0, 10);
    const L = 320, R = 56, ROW = 32;
    const link = (id) => `<a href="${D.base}/members/${id}/"><tspan fill="${COLORS[0]}">${esc(D.names[id] ?? id)}</tspan></a>`;
    let body = "", y0 = 0;
    // Key
    body += `<circle cx="6" cy="${y0 + 6}" r="6" fill="#fff" stroke="#8a8a8a" stroke-width="2"/>` + text(18, y0 + 10, "Expected by chance", { size: 12.5 });
    body += `<circle cx="176" cy="${y0 + 6}" r="7" fill="${COLORS[0]}"/>` + text(190, y0 + 10, "Items they actually both signed", { size: 12.5 });
    y0 += 34;
    const panel = (list, head) => {
      if (!list.length) return;
      const vals = list.flatMap((x) => [x.o, x.e]), span = Math.max(...vals) - Math.min(...vals);
      const step = span > 150 ? 50 : span > 60 ? 20 : span > 25 ? 10 : 5;
      const lo = Math.floor(Math.min(...vals) / step) * step, hi = Math.ceil((Math.max(...vals) + step / 3) / step) * step;
      const X = (v) => L + ((v - lo) / (hi - lo)) * (W - L - R);
      body += text(0, y0 + 14, head, { size: 15, weight: 700 });
      const T = y0 + 40, H = T + ROW * list.length;
      for (let t = lo; t <= hi; t += step) body += `<line x1="${X(t)}" x2="${X(t)}" y1="${T - 6}" y2="${H}" stroke="${LINE}"/>` + text(X(t), T - 10, String(t), { size: 11, fill: MUTED, anchor: "middle" });
      list.forEach((x, i) => {
        const y = T + ROW * i + ROW / 2, o = X(x.o), e = X(x.e);
        body += `<g><title>${esc(`${D.names[x.a]} and ${D.names[x.b]}: both signed ${x.o} substantive items; chance predicts ${Math.round(x.e)} (z ${x.z.toFixed(1)})`)}</title>`;
        body += `<line x1="0" x2="${W}" y1="${y + ROW / 2}" y2="${y + ROW / 2}" stroke="${LINE}"/>`;
        body += `<text x="${L - 14}" y="${y + 4.5}" font-family="${FONT}" font-size="13" fill="${INK}" text-anchor="end">${link(x.a)} + ${link(x.b)}</text>`;
        body += `<line x1="${Math.min(o, e)}" x2="${Math.max(o, e)}" y1="${y}" y2="${y}" stroke="${COLORS[0]}" stroke-width="3"/>`;
        body += `<circle cx="${e}" cy="${y}" r="6" fill="#fff" stroke="#8a8a8a" stroke-width="2"/><circle cx="${o}" cy="${y}" r="7" fill="${COLORS[0]}"/>`;
        body += text(W - R + 12, y + 4.5, String(x.o), { size: 13, weight: 700 }) + "</g>";
      });
      y0 = H + 28;
    };
    panel(more, "Sign on together more than chance");
    panel(less, "Less than chance");
    if (!more.length && !less.length) return frame("Who signs on with whom, current Council", "No pair is far from chance yet.", 20, "");
    return frame("Who signs on with whom, current Council", "Co-sponsorship on substantive items: what pairs signed together, against a chance model.", y0, body, "analysis/nullmodel.py");
  },
  divided(p) {
    const ys = []; for (let y = D.first; y <= D.last; y++) ys.push(y);
    const per = Object.fromEntries(ys.map((y) => [y, 0])); for (const d of V.decisions) if (onSubject(d)) per[+d.d.slice(0, 4)]++;
    const max = Math.max(1, ...Object.values(per)), H = 200, lw = 30, cw = (W - lw) / ys.length;
    let body = "";
    ys.forEach((y, j) => {
      const h = (per[y] / max) * (H - 30), on = p.years.includes(y);
      body += vbarEnd(lw + j * cw + 2, H - 30 - h, cw - 4, h, on ? COLORS[0] : COLORS[0] + "55");
      if (per[y] && (on || y % 4 === 0)) body += text(lw + j * cw + cw / 2, H - 34 - h, String(per[y]), { size: 11, fill: on ? INK : MUTED, anchor: "middle" });
      if (y % 4 === 0 || y === D.last) body += text(lw + j * cw + cw / 2, H - 12, String(y), { size: 11.5, fill: MUTED, anchor: "middle" });
    });
    body += `<line x1="${lw}" x2="${W}" y1="${H - 30}" y2="${H - 30}" stroke="${LINE}"/>`;
    return frame(`Divided votes per year since 2000${subjLabel()}`, `Full-Council votes with at least one Yes and one No. ${p.label} is highlighted.`, H, body, `${D.last} is the year so far`);
  },
});

/** The Votes page's period-dependent tiles and tables (plain HTML, so links work and text can be copied). */
export function votesPage(p) {
  const { ds, mem, pair } = votesStats(p), min = minShared(p);
  const link = (m) => `<a href="${D.base}/members/${m}/">${esc(D.names[m] ?? m)}</a>`;
  const rows = Object.values(mem).sort((a, b) => b.no - a.no || a.id.localeCompare(b.id));
  const joint = Object.values(pair).filter((q) => q.bothNo > 0).sort((a, b) => b.bothNo - a.bothNo || b.rate - a.rate).slice(0, 10);
  const partners = (m) => {
    const qs = Object.values(pair).filter((q) => (q.a === m || q.b === m) && q.n >= min);
    const best = Math.max(...qs.map((q) => q.rate));
    return qs.length ? qs.filter((q) => q.rate === best).map((q) => (q.a === m ? q.b : q.a)).map(link).join(", ") + ` <span class="muted small">(${Math.round(best * 100)}%)</span>` : `<span class="muted">too few shared votes</span>`;
  };
  document.getElementById("v-tiles").innerHTML = [
    [fmt(ds.length), `divided votes${subjLabel()}, ${p.label}`],
    [rows[0]?.no ? esc(surname(rows[0].id)) : "—", `most No votes (${rows[0]?.no ?? 0})`],
    [joint[0] ? `${esc(surname(joint[0].a))} &amp; ${esc(surname(joint[0].b))}` : "—", `most often No together (${joint[0]?.bothNo ?? 0} times)`],
    [fmt(V.decisions.filter(onSubject).length), `divided votes since 2000${subjLabel()}`],
  ].map(([n, l]) => `<div class="stat"><div class="stat__n">${n}</div><div class="stat__l">${l}</div></div>`).join("");
  document.getElementById("v-pack").innerHTML = rows.map((r) => `<tr><td>${link(r.id)}</td><td>${r.cast}</td><td>${r.no}</td><td>${r.losing}</td><td>${partners(r.id)}</td></tr>`).join("") || `<tr><td colspan="5" class="muted">No divided votes in this period.</td></tr>`;
  document.getElementById("v-joint").innerHTML = joint.map((q) => `<tr><td>${link(q.a)} and ${link(q.b)}</td><td>${q.bothNo}</td><td>${q.same} of ${q.n} (${Math.round(q.rate * 100)}%)</td></tr>`).join("") || `<tr><td colspan="3" class="muted">No two members voted No together in this period.</td></tr>`;
  const fdate = (s) => new Date(s + "T12:00:00").toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
  document.getElementById("v-list").innerHTML = [...ds].sort((a, b) => b.d.localeCompare(a.d)).map((d) => {
    const no = Object.entries(d.v).filter(([, x]) => !x).map(([m]) => `<a href="${D.base}/members/${m}/">${esc(surname(m))}</a>`).join(", ");
    const t = V.titles[d.f[0]];
    return `<tr><td style="white-space:nowrap">${fdate(d.d)}</td><td>${d.f.map((f) => `<a href="${D.base}/bills/${f}/"><b>${f}</b></a>`).join(", ")}${d.f.length > 1 ? ' <span class="muted small">(voted together)</span>' : ""}${t ? `<div class="small clamp">${esc(t)}</div>` : ""}</td><td style="white-space:nowrap">${d.y}–${d.n}</td><td class="small">${no}</td></tr>`;
  }).join("") || `<tr><td colspan="4" class="muted">No divided votes in this period.</td></tr>`;
  for (const el of document.querySelectorAll("[data-period-label]")) el.textContent = `${p.label}${subjLabel()}`;
}

export function tiles(p, el) {
  const t = sumYears(p.years), tot = t.g.reduce((a, b) => a + b, 0);
  const T = [[fmt(tot), "bills and resolutions filed"], [fmt(t.g[0]), "policy bills filed"], [fmt(t.passed), "bills passed Council"], [fmt(t.law), "became law"], [`${fmt(t.split)} of ${fmt(t.rc)}`, "roll calls with a “no” vote"]];
  el.innerHTML = T.map(([n, l]) => `<div class="stat"><div class="stat__n">${n}</div><div class="small">${l}</div></div>`).join("");
}

// PNG: draw the chart's SVG onto a canvas at 2x. The SVG uses system fonts, so the image matches the page.
// The chart's own sign-off row (see frame) carries both marks and the address, so a chart shared on its own
// still says where it came from.
const M = 28; // a margin all round
const loadImg = (src) => new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = no; i.src = src; });
async function download(fig, p) {
  const svg = fig.querySelector("svg"), vb = svg.viewBox.baseVal, s = 2;
  const chart = await loadImg("data:image/svg+xml;charset=utf-8," + encodeURIComponent(new XMLSerializer().serializeToString(svg)));
  const c = document.createElement("canvas"); const w = vb.width + 2 * M, h = vb.height + 2 * M;
  c.width = w * s; c.height = h * s;
  const ctx = c.getContext("2d"); ctx.scale(s, s);
  ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, w, h);
  ctx.drawImage(chart, M, M, vb.width, vb.height);
  c.toBlob((b) => {
    const a = document.createElement("a"); a.href = URL.createObjectURL(b);
    a.download = `phl-council-${fig.dataset.chart}-${p.label.replace(/[^0-9a-z]+/gi, "-")}.png`.toLowerCase(); a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  });
}

/**
 * Wire a page: `select` holds period values ("y:2026", "t:2024-2027"); toValue maps a select value to one.
 * The period is kept in the URL hash, so a view can be linked and the Stats tabs carry it along.
 */
export function mount({ select, toValue = (v) => v, fromHash = (h) => h, after = null }) {
  D = JSON.parse(document.getElementById("stats-data").textContent);
  const vd = document.getElementById("votes-data"); if (vd) V = JSON.parse(vd.textContent);
  const sel = document.getElementById(select);
  const want = fromHash(location.hash.slice(1));
  if (want && [...sel.options].some((o) => o.value === want)) sel.value = want;
  let cur;
  const tilesEl = document.getElementById("tiles");
  function draw() {
    cur = period(toValue(sel.value));
    if (tilesEl) tiles(cur, tilesEl);
    for (const f of document.querySelectorAll("figure[data-chart]")) f.querySelector(".svg").innerHTML = CHARTS[f.dataset.chart](cur);
    if (after) after(cur);
    history.replaceState(null, "", "#" + cur.value);
    for (const a of document.querySelectorAll("a[data-keep-period]")) a.hash = cur.value;
  }
  sel.addEventListener("change", draw);
  const subjSel = document.getElementById("subject");
  if (subjSel) {
    const q = new URLSearchParams(location.search).get("subject");
    if (q && [...subjSel.options].some((o) => o.value === q)) subjSel.value = q;
    state.subject = subjSel.value;
    subjSel.addEventListener("change", () => {
      state.subject = subjSel.value;
      const u = new URL(location.href); if (state.subject) u.searchParams.set("subject", state.subject); else u.searchParams.delete("subject");
      history.replaceState(null, "", u.pathname + u.search + location.hash);
      draw();
    });
  }
  const sortSel = document.getElementById("sort");
  if (sortSel) sortSel.addEventListener("change", () => { state.sort = sortSel.value; draw(); });
  for (const b of document.querySelectorAll("[data-mode]")) b.addEventListener("click", () => {
    state.mode = b.dataset.mode;
    for (const x of document.querySelectorAll("[data-mode]")) x.setAttribute("aria-pressed", String(x === b));
    draw();
  });
  for (const f of document.querySelectorAll("figure[data-chart]")) f.querySelector(".dl")?.addEventListener("click", () => download(f, cur));
  // A change event, not a direct draw: other scripts on the page that follow the same select redraw too.
  sel.dispatchEvent(new Event("change"));
}
