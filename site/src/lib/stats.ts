// Counts behind the Stats pages, per year and per member, small enough to ship to the browser as JSON.
// The browser adds up whichever years the reader picks (a year or a Council term) and draws the charts.
import { OUTPUT_GROUPS, areaOf, areas, asOf, filedYear, getStore, heardInTranscript, lastCommitteeMeeting, outputGroup, termOfYear, type Bill } from "./data";
import { votesData } from "./votes";

export const FIRST_YEAR = 2000;
const passedCouncil = (b: Bill) => b.outcome === "passed" || b.status === "ENACTED" || /MAYOR/i.test(b.status ?? "");

export interface StatsData {
  years: Record<number, { g: number[]; passed: number; law: number; rc: number; split: number }>;
  per: Record<string, Record<number, { g: number[]; pf: number; pp: number; fl?: number[]; no: number; votes: number; a?: Record<string, number> }>>;
  areas: [string, string][];
  base: string;
  /** Policy bills by filed year: what became of them (FLOW order), and days from introduction to passing Council. */
  flow: Record<number, { f: number[]; days: number[] }>;
  /** Policy bills by filed year and committee: [referred, passed Council, sent there but never heard]. */
  comm: Record<number, Record<string, number[]>>;
  names: Record<string, string>;
  groups: [string, string][];
  first: number;
  last: number;
}

/** What became of a policy bill, furthest step first: became law; passed Council but not law (vetoed, or still with
 *  the Mayor); reported out of committee but never passed; heard in committee but never reported; sent to a committee
 *  but never heard; never sent to a committee. From the bill's Legistar actions and status. A bill counts as heard
 *  when Legistar says HEARING HELD or the transcript shows testimony on it. A committee step with no label, or marked
 *  only RECESSED, is not enough: most of those bills were held before anyone testified. */
export const FLOW = ["law", "passed", "reported", "heard", "unheard", "unsent"] as const;
/** Legistar statuses that put a bill on Council's floor, past committee. */
const ON_FLOOR = /^(REPORTED|IN COUNCIL - )/i;
export function flowOf(b: Bill): (typeof FLOW)[number] {
  if (b.status === "ENACTED") return "law";
  if (passedCouncil(b) || /VETO/i.test(b.status ?? "")) return "passed";
  let st = 0;
  for (const a of b.actions ?? []) {
    const x = (a.action ?? "").toUpperCase();
    if (x.includes("PASSED")) return "passed";
    if (x.includes("REPORTED") || /FIRST READING|SECOND READING|FINAL PASSAGE/.test(x) || x === "READ") st = Math.max(st, 2);
    else if (x.includes("HEARING HELD")) st = Math.max(st, 1);
  }
  if (st === 2 || ON_FLOOR.test(b.status ?? "")) return "reported";
  if (st === 1 || heardInTranscript(b.file_number)) return "heard";
  // No hearing: was it sent to a committee at all? Sending (referral) is the Council President's call. A bill counts
  // as sent when Legistar records a referral or names a committee for it; see `unknown` below for bills with no history.
  const sent = (b.actions ?? []).some((a) => /REFERRED/i.test(a.action ?? "")) || (!!b.committee && b.committee !== "CITY COUNCIL");
  return sent ? "unheard" : "unsent";
}

/** Where an unfinished item from the current Council term is, for the Stage filter on the bills page:
 *  [key, label, what it means]. The first four are the ones that haven't got out of committee. */
export const PLACES = [
  ["unsent", "Not sent to a committee yet", "Introduced, with no committee on record."],
  ["waiting", "In committee, hasn't come up", "Sent to a committee, and no committee meeting on record has taken it up."],
  ["cameup", "Came up in committee, no hearing recorded", "On a committee's agenda, but the record doesn't show a hearing. Most were held at the sponsor's request before anyone testified."],
  ["heard", "Had a hearing, not approved", "A committee held a hearing on it, and Legistar doesn't show the committee sending it to the floor."],
  ["floor", "Out of committee, waiting on a Council vote", "Past committee and on Council's floor."],
  ["mayor", "With the Mayor", "Passed by Council and waiting on the Mayor."],
] as const;
export type Place = (typeof PLACES)[number][0];
export function placeOf(b: Bill): Place | "" {
  // Items from earlier terms died with their term, whatever Legistar still says.
  if (b.type === "COMMUNICATION" || b.outcome === "passed" || b.outcome === "died") return "";
  if (termOfYear(filedYear(b)) !== termOfYear(Number(asOf().slice(0, 4)))) return "";
  const status = (b.status ?? "").toUpperCase();
  if (/MAYOR/.test(status)) return "mayor";
  if (ON_FLOOR.test(status)) return "floor";
  const inside = status === "IN COMMITTEE" || status === "HELD IN COMMITTEE", k = flowOf(b);
  // A bill sent back to committee has floor steps behind it, so its status decides.
  if (!inside && (k === "reported" || k === "passed" || k === "law")) return "floor";
  if (heardInTranscript(b.file_number) || (b.actions ?? []).some((a) => /HEARING HELD/i.test(a.action ?? ""))) return "heard";
  if (status === "HELD IN COMMITTEE" || lastCommitteeMeeting(b.file_number)) return "cameup";
  return k === "unsent" ? "unsent" : "waiting";
}
export const daysToPass = (b: Bill) => {
  const d = (b.actions ?? []).filter((a) => a.date && /PASSED/i.test(a.action ?? "")).map((a) => a.date!.slice(0, 10)).sort()[0];
  if (!d || !b.file_created) return null;
  const n = Math.round((Date.parse(d) - Date.parse(b.file_created.slice(0, 10))) / 864e5);
  return n >= 0 ? n : null;
};
/** "Committee on Streets and Services" -> "Streets and Services"; joint referrals count as "Joint committees". */
const commName = (c?: string) => !c ? "" : /^Joint|^Committees on/.test(c) ? "Joint committees" : c === "CITY COUNCIL" ? "" : c.replace(/^Committee on (the )?/, "").replace(/^Committee of the Whole$/, "Committee of the Whole");

let cached: StatsData | undefined;
export function statsData(): StatsData {
  if (cached) return cached;
  const { bills, members } = getStore();
  const G = OUTPUT_GROUPS.map(([g]) => g);
  const last = Number(asOf().slice(0, 4));
  const years: StatsData["years"] = {};
  const per: StatsData["per"] = {};
  const yr = (y: number) => (years[y] ??= { g: [0, 0, 0, 0, 0], passed: 0, law: 0, rc: 0, split: 0 });
  const flow: StatsData["flow"] = {}, comm: StatsData["comm"] = {};
  const pm = (m: string, y: number) => ((per[m] ??= {})[y] ??= { g: [0, 0, 0, 0, 0], pf: 0, pp: 0, no: 0, votes: 0 });
  for (let y = FIRST_YEAR; y <= last; y++) yr(y);

  for (const b of bills) {
    // Filed: items by kind, and each prime sponsor's share (policy bills: filed, and how many passed Council).
    const y = filedYear(b), g = outputGroup(b);
    const prime = (b.sponsors ?? []).find((s) => s.role === "prime")?.member_id ?? b.prime_sponsor;
    if (g && y >= FIRST_YEAR && y <= last) {
      const i = G.indexOf(g);
      yr(y).g[i]++;
      // "Never sent to committee" needs Legistar to show the bill introduced and not referred. A bill with no readable
      // history (no actions yet, or actions with blank text) and no committee can't be placed, so it is left out.
      const unknown = flowOf(b) === "unsent" && !(b.actions ?? []).some((a) => a.action);
      if (g === "policy" && b.type === "Bill" && !unknown) {
        const fl = (flow[y] ??= { f: [0, 0, 0, 0, 0, 0], days: [] }), k = flowOf(b);
        fl.f[FLOW.indexOf(k)]++;
        const d = daysToPass(b); if (d !== null) fl.days.push(d);
        const c = commName(b.committee);
        if (c) { const r = ((comm[y] ??= {})[c] ??= [0, 0, 0]); r[0]++; if (k === "law" || k === "passed") r[1]++; if (k === "unheard") r[2]++; }
      }
      if (prime) {
        const r = pm(prime, y);
        r.g[i]++;
        if (g === "policy" && b.type === "Bill") { r.pf++; if (passedCouncil(b)) r.pp++; if (!unknown) (r.fl ??= [0, 0, 0, 0, 0, 0])[FLOW.indexOf(flowOf(b))]++; }
        // Subjects: policy bills and routine business only, as on the member comparison.
        const a = areaOf(b);
        if ((g === "policy" || g === "routine") && a && a !== "ceremonial" && a !== "other") (r.a ??= {})[a] = (r.a[a] ?? 0) + 1;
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
  cached = {
    years, per, names, groups: OUTPUT_GROUPS.map(([, label, , color]) => [label, color]), first: FIRST_YEAR, last,
    areas: areas().areas.filter((a) => a.id !== "ceremonial" && a.id !== "other").map((a) => [a.id, a.name]),
    base: import.meta.env.BASE_URL.replace(/\/$/, ""),
    flow, comm,
  };
  for (const f of Object.values(flow)) f.days.sort((a, b) => a - b);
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

/** Divided votes for the browser: every divided decision from analysis/divided.py with each member's
 *  Yes (1) or No (0), and the current Council's co-signing signals from analysis/nullmodel.py.
 *  Pair agreement for any year or term is worked out from these the same way divided.py does it. */
export function votesClientData() {
  const V = votesData();
  const { billsByNumber } = getStore();
  const titles: Record<string, string> = {};
  const decisions = V.decisions.map((d) => {
    for (const f of d.files) titles[f] ??= (billsByNumber.get(f)?.title ?? "").slice(0, 180);
    const v: Record<string, number> = {};
    for (const [m, x] of d.votes) if (x === "Ayes" || x === "Nays") v[m] = x === "Ayes" ? 1 : 0;
    // The subject area of the vote: its first bill's area from taxonomy/bill_areas.csv ("" when it has none).
    const b0 = billsByNumber.get(d.files[0]);
    const a = b0 ? areaOf(b0) ?? "" : "";
    return { d: d.date, f: d.files, y: d.ayes, n: d.nays, v, a: a === "other" ? "" : a };
  });
  const cos = V.signals.filter((x) => x.signal === "cosponsor" && x.z !== null && !x.thin)
    .map((x) => ({ a: x.a, b: x.b, o: x.observed, e: Math.round(x.expected * 10) / 10, z: Math.round(x.z! * 100) / 100 }));
  const areaNames = Object.fromEntries(areas().areas.map((x) => [x.id, x.name]));
  return { available: V.available, asOf: V.asOf, decisions, cos, titles, areaNames };
}
