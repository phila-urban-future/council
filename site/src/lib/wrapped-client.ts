// Ported from the Pennsylvania site's src/lib/wrapped-client.ts, with two additions: squares can rise as well as fall,
// and the opening grid can stand in labeled blocks.
// Browser side of Wrapped: the scroll-driven picture, and the 1080 x 1350 share cards.

/** One item. `c` is its color at each step (an index into the palette), `drop` the step by which it has fallen away
 *  (0 = never), `g` its group in the last step (-1 = none), `up` makes it leave upward: it passed, it didn't fall. */
export interface Square { c: number[]; drop: number; g: number; up?: boolean; b?: number }
/** `blocks` splits the opening grid: [label, step by which the block has gone]. Squares name theirs in `b` and come in block order. */
export interface Story { squares: Square[]; palette: string[]; groups: string[]; counts: number[]; blocks?: [string, number][] }
const clamp = (x: number) => Math.min(1, Math.max(0, x));
const ease = (x: number) => { x = clamp(x); return x * x * x * (x * (6 * x - 15) + 10); };
const mix = (a: number, b: number, k: number) => a + (b - a) * k;
/** Settles a little past 1 and back, so squares land instead of stopping. */
const land = (x: number) => { const y = clamp(x) - 1; return 1 + 2.1 * y * y * y + 1.1 * y * y; };
/** A fixed pseudo-random number per square, so scrolling back up replays the same motion in reverse. */
const rnd = (i: number, k: number) => { const v = Math.sin(i * 127.1 + k * 311.7) * 43758.5453; return v - Math.floor(v); };
const SHADES = 16;

/** Everything on screen is a function of one number, t: -1 as the stage scrolls into view, 0 at the first step, 1 at
 *  the second, and so on. Squares assemble on the way in, fall off the grid between steps, and in the last step fly
 *  into their groups. */
export function story(el: HTMLElement, { squares, palette, groups, counts, blocks = [] }: Story) {
  const canvas = el.querySelector("canvas")!, box = canvas.parentElement!, track = el.querySelector<HTMLElement>("[data-track]")!;
  const stage = track.firstElementChild as HTMLElement, count = el.querySelector<HTMLElement>("[data-count]")!, bar = el.querySelector<HTMLElement>("[data-bar]")!;
  const caps = [...el.querySelectorAll<HTMLElement>("[data-cap]")], dots = [...el.querySelectorAll<HTMLElement>("[data-dot]")];
  const x = canvas.getContext("2d")!, last = caps.length - 1, still = matchMedia("(prefers-reduced-motion: reduce)"), N = squares.length;
  const rgb = palette.map((h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16)));
  // Color strings are made once: building thousands per frame is what makes a canvas like this stutter.
  const shades = palette.map((_, a) => palette.map((_, b) => Array.from({ length: SHADES + 1 }, (_, s) => `rgb(${rgb[a].map((v, i) => Math.round(mix(v, rgb[b][i], s / SHADES))).join()})`)));
  const r1 = squares.map((_, i) => rnd(i, 1)), r2 = squares.map((_, i) => rnd(i, 2) - 0.5);
  const ghost = document.createElement("canvas");
  let W = 0, H = 0, D = 1, M = 0, sa = 0, sb = 0, ax: number[] = [], ay: number[] = [], bx: number[] = [], by: number[] = [], wave: number[] = [], late: number[] = [], labels: [string, number][] = [], heads: [string, number, number][] = [];
  const sizes = blocks.length ? blocks.map((_, k) => squares.filter((s) => s.b === k).length) : [N], HEAD_H = blocks.length ? 20 : 0, GAP = blocks.length ? 8 : 0;

  function layout() {
    D = Math.min(2, devicePixelRatio || 1);
    W = box.clientWidth; H = box.clientHeight;
    // The canvas is wider than its box by a margin, so squares in flight aren't cut off at the edge.
    M = -canvas.offsetLeft;
    canvas.width = Math.round((W + 2 * M) * D); canvas.height = Math.round((H + 2 * M) * D);
    ghost.width = Math.round(W * D); ghost.height = Math.round(H * D);
    // The biggest square that fits every item in the box, capped so a short list doesn't turn into tiles.
    const high = (s: number) => sizes.reduce((h, m) => h + (m ? HEAD_H + Math.ceil(m / Math.floor(W / s)) * s + GAP : 0), -GAP);
    sa = 72; while (high(sa) > H && sa > 1) sa -= 0.25;
    const per = Math.floor(W / sa), tallest = high(sa);
    ax = []; ay = []; heads = [];
    let top = 0;
    sizes.forEach((m, k) => {
      if (!m) return;
      if (blocks.length) heads.push([`${blocks[k][0]} · ${m.toLocaleString()}`, top + 13, blocks[k][1]]);
      top += HEAD_H;
      for (let i = 0; i < m; i++) { ax.push((i % per) * sa); ay.push(top + Math.floor(i / per) * sa); }
      top += Math.ceil(m / per) * sa + GAP;
    });
    wave = squares.map((_, i) => (ax[i] / (per * sa) + ay[i] / tallest) / 2 * 0.8 + r1[i] * 0.2);
    const sets = groups.map((g, k) => [g, squares.flatMap((s, i) => (s.g === k ? [i] : []))] as [string, number[]]).filter(([, m]) => m.length);
    const tall = (s: number) => sets.reduce((h, [, m]) => h + 20 + Math.ceil(m.length / Math.floor(W / s)) * s + 10, 0);
    sb = 48; while (tall(sb) > H && sb > 2) sb -= 0.25;
    bx = []; by = []; late = []; labels = [];
    let y = 0; const pb = Math.floor(W / sb);
    sets.forEach(([g, m], j) => {
      labels.push([`${g} · ${m.length.toLocaleString()}`, y + 13]); y += 20;
      m.forEach((i, k) => { bx[i] = (k % pb) * sb; by[i] = y + Math.floor(k / pb) * sb; late[i] = (j / sets.length) * 0.65 + (k / m.length) * 0.35; });
      y += Math.ceil(m.length / pb) * sb + 10;
    });
    // The imprint every square leaves on the grid, drawn once.
    const gx = ghost.getContext("2d")!; gx.setTransform(D, 0, 0, D, 0, 0); gx.fillStyle = "rgba(255,255,255,.09)";
    const gap = gapOf(sa); for (let i = 0; i < N; i++) gx.fillRect(ax[i], ay[i], sa - gap, sa - gap);
  }
  const gapOf = (s: number) => (s > 14 ? 2 : s > 5 ? 1.2 : 0.8);
  /** A square centered in its cell, scaled and turned about its middle. */
  function sq(px: number, py: number, cell: number, scale: number, turn: number) {
    const s = (cell - gapOf(cell)) * scale, c = (cell - gapOf(cell)) / 2;
    if (!turn || s < 3) { x.fillRect(px + c - s / 2, py + c - s / 2, s, s); return; }
    const cos = Math.cos(turn) * D, sin = Math.sin(turn) * D;
    x.setTransform(cos, sin, -sin, cos, (px + c + M) * D, (py + c + M) * D);
    x.fillRect(-s / 2, -s / 2, s, s);
    x.setTransform(D, 0, 0, D, M * D, M * D);
  }

  let step = -1, said = "";
  function paint(t: number) {
    if (!ax.length) return; // a scroll (a #wrapped link, say) can arrive before the first layout
    const k = Math.max(0, Math.min(last - 1, Math.floor(t))), f = Math.max(0, t - k), inn = clamp(t + 1), end = k === last - 1;
    x.setTransform(D, 0, 0, D, M * D, M * D); x.globalAlpha = 1; x.clearRect(-M, -M, W + 2 * M, H + 2 * M);
    const ga = ease((inn - 0.2) / 0.6) * (end ? 1 - ease((f - 0.1) / 0.4) : 1);
    if (ga > 0) { x.globalAlpha = ga; x.drawImage(ghost, 0, 0, W, H); }
    for (let i = 0; i < N; i++) {
      const s = squares[i];
      if (s.drop && s.drop <= k) continue;
      const c0 = s.c[k], c1 = s.c[k + 1];
      if (inn < 1) { // assembling: dropping into place from above, a wave across the grid
        const q = clamp((inn - 0.25 - wave[i] * 0.4) / 0.33);
        if (!q) continue;
        x.globalAlpha = Math.min(1, q * 2.5); x.fillStyle = shades[c0][c0][0];
        sq(ax[i] + r2[i] * 50 * (1 - q) * (1 - q), ay[i] - (1 - land(q)) * (60 + r1[i] * 90), sa, mix(0.4, 1, q), 0);
      } else if (s.drop === k + 1) { // falling: lets go at its own moment, speeds up, tumbles, fades
        const q = clamp((f - 0.1 - r1[i] * 0.38) / 0.42);
        if (q >= 1) continue;
        x.globalAlpha = 1 - q * q * q; x.fillStyle = shades[c0][c0][0];
        sq(ax[i] + r2[i] * 90 * q, ay[i] + (s.up ? -1 : 1) * q * q * (H * 0.55 + 80) - Math.sin(Math.min(1, q * 4) * Math.PI) * 4, sa, 1 - 0.35 * q, r2[i] * 7 * q);
      } else if (end && s.g >= 0) { // flying to its group
        const p = clamp((f - 0.12 - late[i] * 0.3) / 0.46), q = ease(p), up = Math.sin(p * Math.PI);
        x.globalAlpha = 1; x.fillStyle = shades[c0][c1][Math.round(q * SHADES)];
        sq(mix(ax[i], bx[i], q) + up * r2[i] * W * 0.22, mix(ay[i], by[i], q) - up * (6 + r1[i] * Math.min(H * 0.12, ay[i] * 0.5 + 14)), mix(sa, sb, q), 1 + up * 0.25, up * r2[i] * 2.4);
      } else { // staying: takes its new color as the wave passes, with a small pop
        const q = c0 === c1 ? 0 : clamp((f - 0.14 - wave[i] * 0.4) / 0.26);
        x.globalAlpha = 1; x.fillStyle = shades[c0][c1][Math.round(ease(q) * SHADES)];
        sq(ax[i], ay[i], sa, 1 + Math.sin(q * Math.PI) * (sa < 14 ? 0.5 : 0.16), 0);
      }
    }
    // Each block's label goes as the block does.
    if (heads.length) {
      x.fillStyle = "#fff"; x.font = "600 13px system-ui, sans-serif";
      for (const [l, y, gone] of heads) {
        const a = gone <= k ? 0 : ease((inn - 0.45) / 0.4) * (gone === k + 1 ? 1 - ease((f - 0.1) / 0.3) : 1);
        if (a > 0) { x.globalAlpha = a; x.fillText(l, 0, y, W); }
      }
    }
    if (end) {
      x.fillStyle = "#fff"; x.font = "600 13px system-ui, sans-serif";
      labels.forEach(([l, y], j) => { const q = ease((f - 0.42 - (j / labels.length) * 0.2) / 0.22); if (q) { x.globalAlpha = q; x.fillText(l, (1 - q) * -14, y, W); } });
    }
    const n = Math.round(mix(counts[k], counts[k + 1], ease((f - 0.14) / 0.72)) * (inn < 1 ? ease((inn - 0.3) / 0.65) : 1)).toLocaleString();
    if (n !== said) count.textContent = said = n;
    // Captions drift up through the frame with the scroll. Between steps there is a beat with only the count moving.
    const tc = Math.max(0, t);
    caps.forEach((c, i) => {
      const d = tc - i, o = ease((0.42 - Math.abs(d)) / 0.2);
      c.style.visibility = o > 0.01 ? "visible" : "hidden";
      if (o > 0.01) { c.style.opacity = o.toFixed(3); c.style.transform = `translate3d(0,${(-Math.sign(d) * Math.max(0, Math.abs(d) - 0.12) * 110).toFixed(1)}px,0)`; }
    });
    bar.style.transform = `scaleX(${(tc / last).toFixed(4)})`;
    const now = Math.round(tc);
    if (now !== step) { step = now; dots.forEach((d, i) => { d.classList.toggle("on", i <= now); if (i === now) d.setAttribute("aria-current", "step"); else d.removeAttribute("aria-current"); }); }
  }

  let target = -1, shown = -1, raf = 0, then = 0;
  const measure = () => {
    // The stage's own height, not innerHeight: that jumps when a phone's address bar hides.
    const top = track.getBoundingClientRect().top, vh = stage.offsetHeight, span = track.offsetHeight - vh;
    target = top > 0 ? -clamp(top / vh) : clamp(-top / span) * last;
    if (still.matches) target = Math.max(0, Math.round(target));
  };
  // The picture glides to the scroll position. The glide is timed in milliseconds, so it feels the same at 60 and 120 Hz.
  const frame = (now: number) => {
    const dt = Math.min(50, now - then || 16); then = now;
    shown = still.matches || Math.abs(target - shown) < 0.0008 ? target : target + (shown - target) * Math.exp(-dt / 85);
    paint(shown);
    raf = shown !== target ? requestAnimationFrame(frame) : 0;
  };
  addEventListener("scroll", () => { measure(); if (!raf && target !== shown) { then = 0; raf = requestAnimationFrame(frame); } }, { passive: true });
  dots.forEach((d, i) => d.addEventListener("click", () => {
    const top = track.getBoundingClientRect().top + scrollY, span = track.offsetHeight - stage.offsetHeight;
    scrollTo({ top: top + (span * i) / last, behavior: still.matches ? "auto" : "smooth" });
  }));
  // The caption's height can change the picture's box, so watch the box itself and not just the window.
  new ResizeObserver(() => { layout(); measure(); shown = target; paint(shown); }).observe(box);
}

// ---------------------------------------------------------------- share cards
export interface Card {
  kicker: string; title: string; sub?: string; big?: string; bigLabel?: string; rows: { label: string; value: string; share: number; color?: string }[];
  rowsTitle?: string; lines?: string[]; note: string; url: string; file: string;
}
const HEAD = '"Bricolage Grotesque", "Helvetica Neue", Arial, sans-serif', BODY = '"Inter", system-ui, sans-serif';
const load = (src: string) => new Promise<HTMLImageElement | null>((ok) => { const i = new Image(); i.onload = () => ok(i); i.onerror = () => ok(null); i.src = src; });

export async function drawCard(c: Card, logo: string): Promise<HTMLCanvasElement> {
  await Promise.allSettled([document.fonts.load(`700 60px ${HEAD}`), document.fonts.load(`400 26px ${BODY}`), document.fonts.load(`600 26px ${BODY}`)]);
  const W = 1080, H = 1350, M = 72, w = W - 2 * M, cv = document.createElement("canvas");
  cv.width = W; cv.height = H;
  const x = cv.getContext("2d")!;
  const font = (wt: number, px: number, f = BODY) => { x.font = `${wt} ${px}px ${f}`; };
  const wrap = (s: string, max: number) => s.split(" ").reduce<string[]>((ls, word) => {
    const l = ls.length ? `${ls[ls.length - 1]} ${word}` : word;
    if (ls.length && x.measureText(l).width <= max) ls[ls.length - 1] = l; else ls.push(word);
    return ls;
  }, []);
  const fit = (s: string, max: number) => { if (x.measureText(s).width <= max) return s; while (x.measureText(`${s}…`).width > max) s = s.slice(0, -1); return `${s.trimEnd()}…`; };
  x.fillStyle = "#6a1a49"; x.fillRect(0, 0, W, H);
  x.fillStyle = "#ffe587"; font(600, 24); x.fillText(c.kicker.toUpperCase(), M, 92, w);
  x.fillStyle = "#fff"; font(700, 68, HEAD);
  let y = 172;
  for (const l of wrap(c.title, w)) { x.fillText(l, M, y); y += 70; }
  if (c.sub) { font(600, 30); x.fillText(c.sub, M, y - 14, w); y += 34; }
  if (c.big) {
    y += 96; font(700, 170, HEAD); x.fillStyle = "#ffe587"; x.fillText(c.big, M - 4, y);
    const bw = x.measureText(c.big).width; x.fillStyle = "#fff"; font(600, 32);
    const ls = wrap(c.bigLabel ?? "", w - bw - 28); ls.forEach((l, i) => x.fillText(l, M + bw + 24, y - 6 - (ls.length - 1 - i) * 40));
    y += 34;
  }
  // The rows and lines share what is left above the footer.
  font(400, 27); const lines = (c.lines ?? []).flatMap((l) => wrap(l, w));
  font(400, 21); const notes = wrap(c.note, w);
  const foot = H - 150, bottom = foot - 26 - notes.length * 29 - (lines.length ? lines.length * 38 + 24 : 0);
  y += 26;
  if (c.rowsTitle) { x.fillStyle = "#ffe587"; font(600, 26); y += 14; x.fillText(c.rowsTitle, M, y); y += 14; }
  const rh = Math.min(108, (bottom - y) / Math.max(1, c.rows.length));
  for (const r of c.rows) {
    x.fillStyle = "#fff"; font(600, 27); const vw = x.measureText(r.value).width; x.fillText(r.value, W - M - vw, y + rh * 0.45);
    font(400, 27); x.fillText(fit(r.label, w - vw - 24), M, y + rh * 0.45);
    x.fillStyle = "rgba(255,255,255,.18)"; x.fillRect(M, y + rh * 0.45 + 12, w, 12);
    x.fillStyle = r.color ?? "#91cfa7"; x.fillRect(M, y + rh * 0.45 + 12, Math.max(r.share > 0 ? 4 : 0, w * r.share), 12);
    y += rh;
  }
  // Follow the rows, unless they already fill the card.
  y = Math.min(y + 40, foot - 26 - notes.length * 29 - lines.length * 38);
  x.fillStyle = "#fff"; font(400, 27); lines.forEach((l, i) => x.fillText(l, M, y + i * 38));
  x.fillStyle = "rgba(255,255,255,.8)"; font(400, 21); notes.forEach((l, i) => x.fillText(l, M, foot - 8 - (notes.length - 1 - i) * 29));
  x.fillStyle = "rgba(255,255,255,.35)"; x.fillRect(M, foot + 16, w, 2);
  const mark = await load(logo);
  if (mark) x.drawImage(mark, M, foot + 40, (68 * mark.width) / mark.height, 68);
  x.fillStyle = "#fff"; font(600, 23); x.textAlign = "right"; x.fillText(c.url, W - M, foot + 82);
  return cv;
}

/** Phones get the system share sheet with the image attached; everything else downloads it. */
export async function shareCard(c: Card, logo: string) {
  const blob = await new Promise<Blob>(async (ok) => (await drawCard(c, logo)).toBlob((b) => ok(b!), "image/png"));
  const file = new File([blob], `${c.file}.png`, { type: "image/png" });
  if (matchMedia("(pointer: coarse)").matches && navigator.canShare?.({ files: [file] })) {
    try { await navigator.share({ files: [file] }); return; } catch (e) { if ((e as Error).name === "AbortError") return; }
  }
  const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = file.name; a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
