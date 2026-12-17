// Counts behind the Stats pages, per year and per member, small enough to ship to the browser as JSON.
// The browser adds up whichever years the reader picks (a year or a Council term) and draws the charts.
import { OUTPUT_GROUPS, asOf, filedYear, getStore, outputGroup, type Bill } from "./data";

export const FIRST_YEAR = 2000;
const passedCouncil = (b: Bill) => b.outcome === "passed" || b.status === "ENACTED" || /MAYOR/i.test(b.status ?? "");

export interface StatsData {
  years: Record<number, { g: number[]; passed: number; law: number; rc: number; split: number }>;
  per: Record<string, Record<number, { g: number[]; pf: number; pp: number; no: number; votes: number }>>;
  names: Record<string, string>;
  groups: [string, string][];
  first: number;
  last: number;
}

let cached: StatsData | undefined;
export function statsData(): StatsData {
  if (cached) return cached;
  const { bills, members } = getStore();
  const G = OUTPUT_GROUPS.map(([g]) => g);
  const last = Number(asOf().slice(0, 4));
  const years: StatsData["years"] = {};
  const per: StatsData["per"] = {};
  const yr = (y: number) => (years[y] ??= { g: [0, 0, 0, 0], passed: 0, law: 0, rc: 0, split: 0 });
  const pm = (m: string, y: number) => ((per[m] ??= {})[y] ??= { g: [0, 0, 0, 0], pf: 0, pp: 0, no: 0, votes: 0 });
  for (let y = FIRST_YEAR; y <= last; y++) yr(y);

  for (const b of bills) {
    // Filed: items by kind, and each prime sponsor's share (policy bills: filed, and how many passed Council).
    const y = filedYear(b), g = outputGroup(b);
    const prime = (b.sponsors ?? []).find((s) => s.role === "prime")?.member_id ?? b.prime_sponsor;
    if (g && y >= FIRST_YEAR && y <= last) {
      const i = G.indexOf(g);
      yr(y).g[i]++;
      if (prime) {
        const r = pm(prime, y);
        r.g[i]++;
        if (g === "policy" && b.type === "Bill") { r.pf++; if (passedCouncil(b)) r.pp++; }
      }
    }
    // Passed: bills by the year of their final action.
    const fy = Number((b.final_action ?? "").slice(0, 4));
    if (b.type === "Bill" && fy >= FIRST_YEAR && fy <= last && passedCouncil(b)) {
      yr(fy).passed++;
      if (b.status === "ENACTED") yr(fy).law++;
    }
    // Roll calls: how many had a "no", and each member's votes.
    for (const rc of b.roll_calls ?? []) {
      const ry = Number(rc.date.slice(0, 4));
      if (ry < FIRST_YEAR || ry > last) continue;
      const vs = Object.entries(rc.votes ?? {});
      yr(ry).rc++;
      if (vs.some(([, v]) => v === "Nays")) yr(ry).split++;
      for (const [m, v] of vs) { const r = pm(m, ry); r.votes++; if (v === "Nays") r.no++; }
    }
  }
  const names = Object.fromEntries(Object.keys(per).map((m) => [m, members.get(m)?.full_name ?? m]));
  cached = { years, per, names, groups: OUTPUT_GROUPS.map(([, label, , color]) => [label, color]), first: FIRST_YEAR, last };
  return cached;
}

/** Picker options: every year since 2000 (newest first) and every Council term. */
export function periodOptions() {
  const last = statsData().last;
  const terms: string[] = [];
  for (let s = last - (last % 4); s >= FIRST_YEAR; s -= 4) terms.push(`${s}-${s + 3}`);
  const years = Array.from({ length: last - FIRST_YEAR + 1 }, (_, i) => last - i);
  return { last, years, terms };
}
