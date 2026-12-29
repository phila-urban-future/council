// Reads the gitsheets store (the TOML records one level up) at build time and
// builds the indexes the pages need. Nothing here is editorial: every value
// is either a field from a record or computed from fields in records.
//
// PHL_DATA_DIR points at a checkout of phl-council-data; it defaults to the
// repository this site lives in.

import fs from "node:fs";
import path from "node:path";
import { parse } from "smol-toml";

export type VoteValue = "Ayes" | "Nays" | "Absent" | "Abstain" | "Present" | "Excused";
export type Outcome = "passed" | "died" | "in-or-held-committee" | "pending";

export interface Sponsor { member_id: string; legistar_name?: string; role: "prime" | "co"; seq: number }
export interface Action { seq: number; date?: string; body?: string; action?: string; result?: string; tally?: string; history_url?: string }
export interface RollCall { date: string; tally?: string; history_url: string; votes: Record<string, VoteValue>; legistar_names?: Record<string, string> }
export interface Bill {
  file_number: string; file_year: string; year: number; type: string; work_kind: string;
  title?: string; status?: string; outcome?: Outcome; committee?: string;
  file_created?: string; final_action?: string; url: string;
  prime_sponsor?: string; sponsors?: Sponsor[]; index_terms?: string[];
  code_sections?: { title_num?: string; section_ref?: string; src: "legistar" | "inferred" }[];
  actions?: Action[]; roll_calls?: RollCall[];
}
export interface Member {
  member_id: string; full_name: string; first_name?: string; legistar_names: string[];
  council_terms?: string; president_terms?: string; first_seen?: string; last_seen?: string;
  term_evidence?: string; note?: string; source?: string;
}
export interface AgendaItem { seq?: number; file_number: string; section?: string; type?: string; sponsor?: string; title?: string; action?: string; result?: string }
export interface Meeting {
  meeting_id: string; body: string; meeting_date: string; meeting_time?: string; location?: string;
  status: "scheduled" | "canceled" | "postponed" | "removed"; detail_url?: string; agenda_url?: string; items?: AgendaItem[];
  /** Where the meeting stood before it last moved. */
  previous_date?: string; previous_time?: string;
}
const OFF: Record<string, string> = { canceled: "Canceled", postponed: "Postponed", removed: "Taken off the calendar" };
/** The word for a meeting that is not going ahead as listed, or "" when it is. */
export const offLabel = (status?: string) => OFF[status ?? ""] ?? "";
/** "Moved from Dec 10, 2026, 10:00 AM", or "" for a meeting that never moved. */
export function movedFrom(m?: Pick<Meeting, "meeting_date" | "previous_date" | "previous_time">): string {
  if (!m?.previous_date) return "";
  const day = m.previous_date === m.meeting_date ? "" : fmtDate(m.previous_date);
  return `Moved from ${[day, m.previous_time].filter(Boolean).join(", ")}`;
}

/** The site's name and the plain words that go with it in the masthead and page titles,
 *  so search engines and readers see what it is: "Second Reading: the Philadelphia City Council record". */
export const SITE_NAME = "Second Reading";
export const TAGLINE = "the Philadelphia City Council record";
export const PLACE = "Philadelphia City Council";

/** A bill's title cut to fit a page title: boilerplate tails dropped, then cut at a word near `max`. */
export function shortTitle(t: string | undefined, max = 72): string {
  if (!t) return "";
  let s = t.replace(/\s+/g, " ").trim()
    .replace(/[,;]?\s*(all )?under certain terms and conditions\.?$/i, "")
    .replace(/[,;]?\s*and making certain technical changes\.?$/i, "")
    .replace(/\.$/, "");
  if (s.length <= max) return s;
  s = s.slice(0, max);
  return s.slice(0, Math.max(s.lastIndexOf(" "), max - 15)).replace(/[,;:\s]+$/, "") + "…";
}

export const DATA_DIR = path.resolve(process.env.PHL_DATA_DIR ?? path.join(process.cwd(), ".."));
export const REPO = "https://github.com/phila-urban-future/council";

function walk(dir: string): string[] {
  if (!fs.existsSync(dir)) return [];
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap((e) =>
    e.isDirectory() ? walk(path.join(dir, e.name)) : e.name.endsWith(".toml") ? [path.join(dir, e.name)] : []);
}
const readSheet = <T>(name: string): T[] =>
  walk(path.join(DATA_DIR, name)).map((f) => parse(fs.readFileSync(f, "utf8")) as unknown as T);

// ---------------------------------------------------------------- kinds and outcomes
// The same groups PHL-viz uses, so ceremonial items and communications don't pad
// the picture of substantive work. "Substantive" matches docs/DATA_NOTES.md.
export const SUBSTANTIVE = new Set(["code_amendment", "zoning_map", "fiscal", "land_disposition", "contract", "other_substantive"]);
export type KindGroup = "sub" | "oth" | "com" | "cer";
export const KIND_GROUPS: [KindGroup, string, string][] = [
  ["sub", "Substantive (code changes, zoning, land, money, contracts, appointments)", "var(--k-sub)"],
  ["oth", "Other resolutions (hearings, advocacy, procedure)", "var(--k-oth)"],
  ["com", "Communications", "var(--k-com)"],
  ["cer", "Ceremonial", "var(--k-cer)"],
];
export function kindGroup(kind: string): KindGroup {
  if (SUBSTANTIVE.has(kind) || kind === "appointment") return "sub";
  if (kind === "communication") return "com";
  if (kind === "ceremonial") return "cer";
  return "oth";
}
export const KIND_LABELS: Record<string, string> = {
  code_amendment: "Code amendment", zoning_map: "Zoning map change", fiscal: "Budget, tax or bond",
  land_disposition: "Land sale or lease", contract: "Contract", appointment: "Appointment",
  other_substantive: "Other ordinance or action", other_resolution: "Other resolution", advocacy: "Advocacy resolution",
  hearing_authorization: "Hearing resolution", procedural: "Procedural", ceremonial: "Ceremonial", communication: "Communication",
};
export const kindLabel = (k: string) => KIND_LABELS[k] ?? k;

export type OutGroup = "passed" | "pending" | "died";
export const OUT_GROUPS: [OutGroup, string, string][] = [
  ["passed", "Passed or adopted", "var(--o-passed)"],
  ["pending", "Still pending or held", "var(--o-pending)"],
  ["died", "Lapsed, withdrawn, failed or filed", "var(--o-died)"],
];
export const outGroup = (o?: string): OutGroup => (o === "passed" ? "passed" : o === "died" ? "died" : "pending");
/** Legistar's status in sentence case: "IN COUNCIL - SECOND READING" -> "In Council, second reading". */
export function statusLabel(s?: string): string {
  if (!s) return "";
  const t = s.toLowerCase().replace(/ - /g, ", ").replace(/\bcouncil\b/g, "Council").replace(/\bmayor's\b/g, "Mayor's");
  return t.charAt(0).toUpperCase() + t.slice(1);
}
/** Legistar's body names: "CITY COUNCIL" -> "Council", "MAYOR" -> "Mayor"; committees as printed. */
export function bodyLabel(b?: string): string {
  if (!b) return "";
  if (b === "CITY COUNCIL") return "Council";
  return b === b.toUpperCase() ? b.charAt(0) + b.slice(1).toLowerCase() : b;
}
export const typeLabel = (t: string) => (t === "COMMUNICATION" ? "Communication" : t);

// ---------------------------------------------------------------- store
interface Store {
  bills: Bill[];
  billsByNumber: Map<string, Bill>;
  members: Map<string, Member>;
  sponsoredBy: Map<string, { bill: Bill; role: "prime" | "co" }[]>;
  votesBy: Map<string, number>;
  meetings: Meeting[];
  agendaFor: Map<string, { meeting: Meeting; item: AgendaItem }[]>;
}

const filed = (b: Bill) => b.file_created ?? `${b.year}-01-01`;
export const filedYear = (b: Bill) => Number(filed(b).slice(0, 4));

let store: Store | null = null;
export function getStore(): Store {
  if (store) return store;
  const bills = readSheet<Bill>("bills").sort((a, b) => filed(b).localeCompare(filed(a)) || b.file_number.localeCompare(a.file_number));
  const members = new Map(readSheet<Member>("members").map((m) => [m.member_id, m]));
  const sponsoredBy = new Map<string, { bill: Bill; role: "prime" | "co" }[]>();
  const votesBy = new Map<string, number>();
  for (const bill of bills) {
    for (const s of bill.sponsors ?? []) {
      if (!sponsoredBy.has(s.member_id)) sponsoredBy.set(s.member_id, []);
      sponsoredBy.get(s.member_id)!.push({ bill, role: s.role });
    }
    for (const rc of bill.roll_calls ?? []) for (const id of Object.keys(rc.votes)) votesBy.set(id, (votesBy.get(id) ?? 0) + 1);
  }
  const meetings = readSheet<Meeting>("meetings").sort((a, b) => b.meeting_date.localeCompare(a.meeting_date));
  const agendaFor = new Map<string, { meeting: Meeting; item: AgendaItem }[]>();
  for (const meeting of meetings) for (const item of meeting.items ?? []) {
    if (!agendaFor.has(item.file_number)) agendaFor.set(item.file_number, []);
    agendaFor.get(item.file_number)!.push({ meeting, item });
  }
  store = { bills, billsByNumber: new Map(bills.map((b) => [b.file_number, b])), members, sponsoredBy, votesBy, meetings, agendaFor };
  return store;
}

/** The newest date anywhere in the record: the "data through" line. */
export function asOf(): string {
  let d = "";
  for (const b of getStore().bills) {
    if (b.file_created && b.file_created > d) d = b.file_created;
    for (const a of b.actions ?? []) if (a.date && a.date > d) d = a.date;
  }
  return d;
}

export const memberName = (id?: string) => (id ? getStore().members.get(id)?.full_name ?? id : "");
/** A member still active when the record was last updated. */
export const isCurrent = (m: Member) => !!m.council_terms?.includes("present");

export const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
export function fmtDate(iso?: string): string {
  if (!iso) return "";
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });
}
/** "Zimmerman, David" for sorting people by last name; suffixes (Jr., III) are skipped. */
export function sortName(full: string): string {
  const parts = full.replace(/,/g, "").split(/\s+/).filter(Boolean);
  const suffix = /^(jr\.?|sr\.?|ii|iii|iv)$/i;
  let i = parts.length - 1;
  while (i > 0 && suffix.test(parts[i])) i--;
  return `${parts[i]}, ${parts.slice(0, i).join(" ")}`.toLowerCase();
}
export const VOTE_ORDER: Record<string, number> = { Ayes: 0, Nays: 1, Abstain: 2, Present: 3, Absent: 4, Excused: 5 };
// CPUF mulberry and orange for Aye and Nay (the pair passes the colorblind check; green and orange
// did not). Nays also carry a ✕ wherever they are drawn. The rest are no vote either way: gray for
// abstain/present, an empty dashed seat for absent/excused.
export const VOTE_COLORS: Record<string, string> = { Ayes: "#8A2860", Nays: "#D77A32", Abstain: "#9A8F95", Present: "#9A8F95", Absent: "#FFFFFF", Excused: "#FFFFFF" };
export const EMPTY_VOTE = new Set(["Absent", "Excused"]);

/** The seat a member held on a date, read from council_terms ("District 7: 1988 – 1992; At-large: 2004 – 2012"). */
export type Seat = { kind: "district"; n: number } | { kind: "at-large" };
export function seatOf(m: Member | undefined, iso: string): Seat | undefined {
  if (!m?.council_terms) return undefined;
  const y = Number(iso.slice(0, 4));
  const segs = m.council_terms.split(";").map((t) => {
    const ys = [...t.matchAll(/\b(19|20)\d{2}\b/g)].map((x) => Number(x[0]));
    const seat: Seat = /^\s*District\s+(\d+)/i.test(t) ? { kind: "district", n: Number(/District\s+(\d+)/i.exec(t)![1]) } : { kind: "at-large" };
    return { seat, from: ys[0] ?? 0, to: /present/i.test(t) ? 9999 : ys[1] ?? ys[0] ?? 9999 };
  });
  const hit = segs.filter((s) => s.from <= y && y <= s.to).sort((a, b) => b.from - a.from)[0];
  return (hit ?? segs[segs.length - 1]).seat;
}

// Council leadership by date: Council President from each member's president_terms; the floor leaders and whips
// from taxonomy/leadership.csv (member_id, role, start, end; a blank end means still serving).
let leadCache: { member_id: string; role: string; start: string; end: string }[] | null = null;
export function roleOf(m: Member | undefined, iso: string): string | null {
  if (!m) return null;
  if (m.president_terms) {
    const ys = [...m.president_terms.matchAll(/\b(19|20)\d{2}\b/g)].map((x) => Number(x[0]));
    const y = Number(iso.slice(0, 4)), to = /present/i.test(m.president_terms) ? 9999 : ys[1] ?? 9999;
    if (ys[0] && ys[0] <= y && y < to) return "Council President";
  }
  leadCache ??= readCsv(path.join(DATA_DIR, "taxonomy", "leadership.csv")) as typeof leadCache;
  const r = leadCache!.find((x) => x.member_id === m.member_id && x.start <= iso && (!x.end || iso <= x.end));
  return r?.role ?? null;
}

/** Votes counted from the per-member record. */
export function countVotes(rc: RollCall): Record<string, number> {
  const c: Record<string, number> = {};
  for (const v of Object.values(rc.votes)) c[v] = (c[v] ?? 0) + 1;
  return c;
}

// ---------------------------------------------------------------- subject areas
// taxonomy/shared_areas.csv and taxonomy/bill_areas.csv: one computed subject area per item,
// shared with the Pennsylvania record. Built by published rules (taxonomy/README.md).
export interface Area { id: string; name: string; about: string }

export function readCsv(file: string): Record<string, string>[] {
  if (!fs.existsSync(file)) return [];
  const text = fs.readFileSync(file, "utf8");
  const rows: string[][] = [];
  let row: string[] = [], cur = "", q = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (q) { if (c === '"' && text[i + 1] === '"') { cur += '"'; i++; } else if (c === '"') q = false; else cur += c; }
    else if (c === '"') q = true;
    else if (c === ",") { row.push(cur); cur = ""; }
    else if (c === "\n" || c === "\r") { if (c === "\r" && text[i + 1] === "\n") i++; row.push(cur); cur = ""; if (row.some(Boolean)) rows.push(row); row = []; }
    else cur += c;
  }
  if (cur || row.length) { row.push(cur); rows.push(row); }
  const [head, ...body] = rows;
  return body.map((r) => Object.fromEntries(head.map((h, i) => [h, r[i] ?? ""])));
}

let areaCache: { areas: Area[]; byBill: Map<string, string> } | null = null;
export function areas() {
  if (areaCache) return areaCache;
  const tax = path.join(DATA_DIR, "taxonomy");
  const list = readCsv(path.join(tax, "shared_areas.csv")).map((r) => ({ id: r.area_id, name: r.area, about: r["what belongs here"] ?? "" }));
  const byBill = new Map(readCsv(path.join(tax, "bill_areas.csv")).map((r) => [r.file_number, r.area_id]));
  areaCache = { areas: list, byBill };
  return areaCache;
}
export const areaOf = (b: Bill) => areas().byBill.get(b.file_number);
// zoning_remaps/index.csv: for rezoning bills pending since CPUF began saving the City's zoning map
// weekly (September 2026), the zoning areas the City marked as changing and their total area.
export interface ZoningRemap { polygons: number; acres: number; snapshot: string; flag: string }
let remapCache: Map<string, ZoningRemap> | null = null;
export function zoningRemap(fn: string): ZoningRemap | undefined {
  remapCache ??= new Map(readCsv(path.join(DATA_DIR, "zoning_remaps", "index.csv")).map((r) => [r.file_number, {
    polygons: Number(r.polygon_count), acres: Number(r.area_sqft) / 43560, snapshot: r.before_state_snapshot, flag: r.pending_flag,
  }]));
  return remapCache.get(fn);
}
// What a passed bill did to zoning, from zoning_history/: the land it rezoned (measured by comparing
// dated copies of the City's zoning map, or the planning department's outline before 2015) and the
// overlay districts it created, amended or repealed (read from bill titles).
export interface ZoningChanges {
  acres?: number; parcels?: number; source?: string;      // snapshot_diff or dpd_layer
  pairs: { from: string; to: string; acres: number }[]; // largest first
  status?: string; note?: string;                        // when the map shows no measured change
  overlayKind?: string; overlays: string[];
}
let zchCache: Map<string, ZoningChanges> | null = null;
export function zoningChanges(fn: string): ZoningChanges | undefined {
  if (!zchCache) {
    const zh = (f: string) => path.join(DATA_DIR, "zoning_history", f);
    const m = new Map<string, ZoningChanges>();
    const get = (k: string) => { let z = m.get(k); if (!z) m.set(k, z = { pairs: [], overlays: [] }); return z; };
    if (fs.existsSync(zh("bills.csv"))) {
      for (const r of readCsv(zh("bills.csv"))) if (r.acres) Object.assign(get(r.file_number), { acres: Number(r.acres), parcels: Number(r.parcels), source: r.source });
      for (const f of ["bills_2012_2019_status.csv", "bills_since_2020_status.csv"])
        for (const r of readCsv(zh(f))) if (r.status !== "measured") Object.assign(get(r.file_number), { status: r.status, note: r.note });
      const pairs = new Map<string, Map<string, number>>();
      for (const r of readCsv(zh("changes.csv"))) {
        if (!r.old_code || !r.new_code || !/^matched|^dpd/.test(r.attribution)) continue;
        const p = pairs.get(r.file_number) ?? new Map<string, number>(); pairs.set(r.file_number, p);
        const k = `${r.old_code}\t${r.new_code}`; p.set(k, (p.get(k) ?? 0) + Number(r.acres));
      }
      for (const [k, p] of pairs) get(k).pairs = [...p].map(([s, a]) => { const [from, to] = s.split("\t"); return { from, to, acres: a }; }).sort((a, b) => b.acres - a.acres);
      for (const r of readCsv(zh("overlay_bills.csv"))) if (r.kind !== "map_change")
        Object.assign(get(r.file_number), { overlayKind: r.kind, overlays: r.overlays_named.split(";").map((s) => s.trim()).filter(Boolean).map((s) => `/${s}`) });
    }
    zchCache = m;
  }
  return zchCache.get(fn);
}
export const OVERLAY_KIND: Record<string, string> = {
  creates_overlay: "Creates", amends_overlay_rules: "Amends the rules of",
  // The one bill of this kind (130274) repealed the /CDO section and replaced it with new rules.
  repeals: "Repeals and replaces the rules of",
};

// A member's zoning totals since the 2012 Zoning Code, from BPN (Build Philly Now): bills they led that
// became law. Rezonings with fewer than ten properties have no homes figure in the file.
export interface MemberZoning {
  map?: { bills: number; acres: number; properties: number; up: number; down: number; netHomes?: number };
  overlay?: { bills: number; created: number; expanded: number; shrunk: number; amended: number; repealed: number; stricter: number; looser: number; bothWays: number };
}
let mzCache: Map<string, MemberZoning> | null = null;
export function memberZoning(id: string): MemberZoning | undefined {
  if (!mzCache) {
    const zh = (f: string) => path.join(DATA_DIR, "zoning_history", f);
    const m = new Map<string, MemberZoning>();
    const get = (k: string) => { let z = m.get(k); if (!z) m.set(k, z = {}); return z; };
    if (fs.existsSync(zh("council_aggregates.csv"))) for (const r of readCsv(zh("council_aggregates.csv")))
      if (r.group === "member" && r.basis === "measured_map_change") get(r.member_id).map = {
        bills: Number(r.bills), acres: Number(r.acres), properties: Number(r.property_rezonings), up: Number(r.properties_upzoned), down: Number(r.properties_downzoned),
        netHomes: r.net_homes_lots_under_1_acre === "" ? undefined : Number(r.net_homes_lots_under_1_acre),
      };
    if (fs.existsSync(zh("overlay_member_terms.csv"))) for (const r of readCsv(zh("overlay_member_terms.csv")))
      if (r.group === "member" && r.term === "all") get(r.prime_sponsor).overlay = {
        bills: Number(r.bills), created: Number(r.created), expanded: Number(r.expanded), shrunk: Number(r.shrunk), amended: Number(r.amended), repealed: Number(r.repealed_or_renamed),
        stricter: Number(r.use_rules_stricter), looser: Number(r.use_rules_looser), bothWays: Number(r.use_rules_both_ways),
      };
    mzCache = m;
  }
  return mzCache.get(id);
}

// Everyone who has held a district's seat since the 2012 Zoning Code, oldest first, with their zoning-map totals,
// for comparing a member with the people who held the seat before. Totals are all the bills each member led.
export interface SeatZoning { member: Member; years: string; map?: MemberZoning["map"]; planShare?: number; inDistrict?: number }
let szCache: Map<number, SeatZoning[]> | null = null;
export function districtZoning(n: number): SeatZoning[] {
  if (!szCache) {
    const m = new Map<number, SeatZoning[]>();
    // Lots rezoned per sponsor: how many by bills that carried out a City Planning district plan, how many inside the
    // sponsor's district (on the district map before or after the 2024 lines). zoning_history names sponsors by last name.
    const zh = (f: string) => path.join(DATA_DIR, "zoning_history", f);
    const ids = new Map<string, string>();
    const plan = new Map<string, [number, number]>(), where = new Map<string, Map<string, number>>(), all = new Map<string, number>();
    if (fs.existsSync(zh("council_aggregates.csv"))) {
      for (const r of readCsv(zh("council_aggregates.csv"))) if (r.group === "member") ids.set(r.prime_sponsor, r.member_id);
      for (const r of readCsv(zh("bills.csv"))) {
        const id = ids.get(r.prime_sponsor);
        if (r.source !== "snapshot_diff" || !id) continue;
        const p = plan.get(id) ?? [0, 0]; plan.set(id, p);
        p[1] += Number(r.parcels); if (r.origination === "DistrictPlan") p[0] += Number(r.parcels);
      }
      for (const r of readCsv(zh("changes.csv"))) {
        const id = ids.get(r.prime_sponsor);
        if (r.source !== "snapshot_diff" || !id) continue;
        const w = where.get(id) ?? new Map<string, number>(); where.set(id, w);
        all.set(id, (all.get(id) ?? 0) + Number(r.parcels));
        for (const d of new Set([r.council_district_2016, r.council_district_2024])) w.set(String(Number(d)), (w.get(String(Number(d))) ?? 0) + Number(r.parcels));
      }
    }
    for (const member of getStore().members.values()) for (const seg of (member.council_terms ?? "").split(";")) {
      const d = /^\s*District\s+(\d+)/i.exec(seg);
      const ys = [...seg.matchAll(/\b(?:19|20)\d{2}\b/g)].map((x) => Number(x[0]));
      const now = /present/i.test(seg), to = now ? 9999 : ys[1] ?? 0;
      if (!d || !ys.length || to <= 2012) continue;
      const p = plan.get(member.member_id), a = all.get(member.member_id);
      const list = m.get(Number(d[1])) ?? []; m.set(Number(d[1]), list);
      list.push({
        member, years: `${ys[0]}–${now ? "present" : to}`, map: memberZoning(member.member_id)?.map,
        planShare: p && p[1] ? p[0] / p[1] : undefined, inDistrict: a ? (where.get(member.member_id)?.get(d[1]) ?? 0) / a : undefined,
      });
    }
    for (const l of m.values()) l.sort((a, b) => Number(a.years.slice(0, 4)) - Number(b.years.slice(0, 4)));
    szCache = m;
  }
  return szCache.get(n) ?? [];
}

export const fmtAcres = (a: number) => (a < 0.1 ? "under 0.1 acre" : `${a < 10 ? a.toFixed(1) : Math.round(a).toLocaleString()} acre${a.toFixed(1) === "1.0" ? "" : "s"}`);

export const areaName = (id?: string) => areas().areas.find((a) => a.id === id)?.name ?? id ?? "";

// ---------------------------------------------------------------- what a member's output is made of
// Four groups for comparing members' prime-sponsored items (members/compare). Built from the kind of
// act (taxonomy/bill_acts.csv, the same `work_kind` on each record), the subject area, and a few title
// patterns for district business the kind of act doesn't separate out. Communications come from the
// administration, not members, and are left out.
export type OutputGroup = "policy" | "zoning" | "routine" | "hearing" | "ceremonial";
// Colors checked for color-blind separation (OKLab ΔE ≥ 8 under protan and deutan, every pair); dark labels go on the light sage. Zoning's soil brown was added the same way (worst pair ΔE 10.2 deutan, 16.6 normal vision).
export const OUTPUT_GROUPS: [OutputGroup, string, string, string][] = [
  ["policy", "Policy bills", "Changes to the Code or Charter, budgets, taxes and other ordinances that set policy", "#8A2860"],
  ["zoning", "Zoning map changes", "Ordinances that change the zoning of land on the City's zoning map, from a single lot to a whole neighborhood remapping", "#14A3A0"],
  ["routine", "Routine & district business", "Land sales, sidewalk cafés and other encroachments, parking and traffic rules for a block, contracts, appointments", "#D77A32"],
  ["hearing", "Hearings & positions", "Resolutions that call a hearing, urge action or state Council's position", "#91CFA7"],
  ["ceremonial", "Ceremonial", "Resolutions that honor or recognize someone, and honorary street names", "#3D6FA8"],
];
const ROUTINE_KINDS = new Set(["land_disposition", "contract", "appointment"]);
const POLICY_KINDS = new Set(["code_amendment", "charter_amendment", "fiscal", "other_substantive"]);
// Ordinances and resolutions that apply settled rules to one place: an encroachment, a block's parking
// or traffic, a city purchase, a lot sold through the Land Bank or Redevelopment Authority, a sidewalk café.
const ROUTINE_TITLE = new RegExp([
  "^(authorizing|granting permission)\\b.{0,200}\\bencroachments?\\b",
  "^(establishing|amending)\\b.{0,40}\\bparking regulations? (on|in the vicinity)",
  "^regulating the direction of (movement of )?traffic",
  "^authorizing the commissioner of public property\\b",
  "^authorizing the (philadelphia )?(land bank|redevelopment authority)\\b",
  "^approving the redevelopment (contract|proposal)",
  // One property's permission to build or keep something on the sidewalk: a sidewalk café, a newsstand's conduits.
  "^(authorizing|granting)\\b.{0,160}\\b(construct|install|place)\\b.{0,40}\\b(own|use),? and maintain",
  "^legalizing\\b.{0,60}\\bencroachment",
  "^regulating the placement of\\b.{0,60}\\bloading zone",
  // District land: lots conveyed to the Redevelopment Authority or Land Bank, and urban-renewal contracts.
  "deeds? conveying|redevelopment (contract|proposal)|urban renewal|land bank to dispose|\\blots? or pieces of ground",
].join("|"), "i");
// Resolutions the kind of act leaves as "other" that are plainly one of the other groups. Without these,
// board appointments, district plans and charter questions filled about a quarter of "Hearings & positions".
const ROUTINE_RESOLUTION = new RegExp([
  "^(re)?appointing\\b", "^confirming the (re)?appointment",
  "business improvement district|special services district|neighborhood improvement district|tax increment financing",
  "hearing examiner|application for a permit to sell",
].join("|"), "i");
const CHARTER_QUESTION = /^(proposing|submitting)\b.{0,80}\b(home rule charter|electors)/i;
const CEREMONIAL_TITLE = /^(a resolution )?(commemorat|honoring|in solemn recognition|also naming|adding the (honorable|name))|^(hereby )?(recogniz|proclaim|declar)\w*\b.{0,100}\b(day|days|week|weekend|month|year) (of|in|for)?\b.{0,40}$|^(hereby )?proclaim\w*\b.{0,60}\b(day|week|weekend|month)\b/i;
export function outputGroup(b: Bill): OutputGroup | null {
  const k = b.work_kind, t = (b.title ?? "").replace(/\s+/g, " ").trim();
  if (k === "communication") return null;
  if (k === "ceremonial" || areaOf(b) === "ceremonial" || CEREMONIAL_TITLE.test(t)) return "ceremonial";
  if (k === "zoning_map") return "zoning";
  if (ROUTINE_KINDS.has(k) || ROUTINE_TITLE.test(t) || (b.type === "Resolution" && ROUTINE_RESOLUTION.test(t))) return "routine";
  if (POLICY_KINDS.has(k) || CHARTER_QUESTION.test(t)) return "policy";
  return "hearing";
}

// Policy bills whose effect stops at one site, block, street segment or institution: a one-way street, a stop sign,
// a sidewalk café, one owner's permission to build on the sidewalk, a university master plan. Checked by title.
const STREET = String.raw`[A-Z0-9][\w.'’-]*(?: [A-Z0-9][\w.'’-]*)* (?:Street|Avenue|Road|Boulevard|Drive|Lane|Place|Pike|Parkway|Way|Terrace)`;
const ONE_SITE = new RegExp([
  String.raw`\b(one|two)-way regulation\b`,
  String.raw`^authorizing the installation of\b.{0,60}\b(stop signs?|traffic signals?|signals?)\b`,
  String.raw`\b(stop signs?|traffic (control )?signals?) at the intersection of\b`,
  String.raw`^(granting permission|authorizing)\b.{0,120}\bowner of\b`,
  String.raw`\b(newsstand|sidewalk caf[eé]|canopy|awning|marquee|conduit|vault|ramp|planters?|bollards?)\b.{0,80}\b(at|on|in front of)\b`,
  String.raw`\b(on|along) (both sides of |the (north|south|east|west)(erly)? side of )?` + STREET + String.raw`,? (between|from)\b`,
  String.raw`\b(premises|property) (known as|located at)\b`,
  String.raw`^authorizing the construction of\b.{0,40}\b(sewer|water main|drain)`,
  String.raw`\bmaster plan\b`,
  // Renaming one street, park or building.
  String.raw`\b(changing of the name of|renaming|officially naming)\b`,
].join("|"), "i");
export const oneSite = (b: Bill) => ONE_SITE.test((b.title ?? "").replace(/\s+/g, " "));

/** A bill's title as [what it changes, how]: the name of the Code or Charter section when the title gives one
 *  ("Water and Sewer Rents"), and a short phrase for the change. Without a section name, the label is null and the
 *  phrase is the trimmed title. */
export function titleParts(t: string | undefined, max = 90): [string | null, string] {
  const s = (t ?? "").replace(/\s+/g, " ").trim().replace(/[,;]?\s*(all )?under certain terms and conditions\.?$/i, "").replace(/\.$/, "");
  const clean = (x: string) => cap(shortTitle(x.replace(/[,;]?\s*and making (certain |other )?technical changes/i, "").replace(/^[,;:\s]+/, ""), max));
  const charter = /^proposing an amendment to the (philadelphia )?home rule charter\b.*?\b(?:further )?(?:providing for|relating to|to provide for|by|to)\s+(.+)$/i.exec(s);
  if (charter) return ["Charter change", clean(charter[2])];
  // The innermost section named: "Title 12, entitled "Traffic Code," by amending Chapter 12-800, entitled "Bicycle
  // Regulations," to…" is about bicycle regulations.
  const named = /^.*\bentitled,?\s*["“]([^"”]+?)[,.]?["”],?\s*(.*)$/i.exec(s) ?? /^.*\(\s*["“]([^"”]+?)[,.]?["”]\s*\),?\s*(.*)$/.exec(s);
  if (named) {
    const how = named[2].replace(/^(by|to|so as to|in order to|that|which|providing for|and)\s+/i, "");
    return [shortTitle(named[1].replace(/^\/[A-Z]+,\s*/, ""), 60), how ? clean(how) : ""];
  }
  return [null, clean(s)];
}

// Bills introduced for the administration: the Mayor sent them. Council logs each transmittal as a communication,
// either "Transmitting a bill authorizing…" or a letter ending "…the following proposed Ordinance: AN ORDINANCE
// Authorizing…". A bill counts when its title matches the transmitted title and it was filed within 120 days
// after the letter. The yearly budget items (operating and capital budgets, appropriation transfers, bond and
// revenue ordinances) count even when the letter's wording differs.
const ADMIN_TITLE = /^(authorizing transfers in appropriations|to adopt a fiscal (year )?\d+ capital budget|to adopt a capital program|to amend bill no\. \d+\b.{0,120}\bcapital (program|budget)|making (operating |capital )?appropriations|adopting the (fiscal year \d+ )?(operating|capital) budget|approving the (amendment of the )?fiscal year \d+ capital (budget|program)|adopting the six-year capital program|(constituting|amending) the [\w-]+ supplemental ordinance|authorizing the issuance\b.{0,40}\b(general obligation|revenue) bonds|authorizing an increase in the non-electoral indebtedness)/i;
let admin: Set<string> | null = null;
// Long enough to get past the boilerplate opening ("Amending Title 14 of The Philadelphia Code, entitled…").
const tnorm = (t: string) => t.toLowerCase().replace(/^an? (ordinance|resolution|bill)s?\s*/, "").replace(/[^a-z0-9]+/g, " ").trim();
const tkey = (t: string) => tnorm(t).slice(0, 90);
export function forMayor(b: Bill): boolean {
  if (!admin) {
    admin = new Set();
    const sent = new Map<string, [number, string][]>();
    for (const c of getStore().bills) {
      if (c.work_kind !== "communication") continue;
      const t = (c.title ?? "").replace(/\s+/g, " ");
      const m = /\b(?:transmitting (?:a|an|the) (?:proposed )?(?:bill|ordinance|resolution)s?(?: entitled)?|following proposed (?:ordinance|resolution|bill)s?:\s*(?:an? (?:ordinance|resolution)))[,:]?\s+(.+)$/i.exec(t);
      if (!m) continue;
      const full = tnorm(m[1]);
      if (full.length < 60) continue;
      sent.set(tkey(full), [...(sent.get(tkey(full)) ?? []), [Date.parse(filed(c)), full]]);
    }
    for (const x of getStore().bills) {
      if (x.work_kind === "communication") continue;
      const d = Date.parse(filed(x)), own = tnorm(x.title ?? ""), hits = sent.get(tkey(own));
      // The letter's copy of the title can be cut short, so compare as far as the shorter of the two runs (at least 160).
      const same = (t: string) => { const n = Math.min(t.length, own.length); return n >= 160 || n === own.length ? t.slice(0, n) === own.slice(0, n) : false; };
      if (hits?.some(([h, t]) => d - h >= -7 * 864e5 && d - h <= 120 * 864e5 && same(t)) || ADMIN_TITLE.test((x.title ?? "").replace(/\s+/g, " "))) admin.add(x.file_number);
    }
  }
  return admin.has(b.file_number);
}

/** The Council term an item was filed in: "2024-2027" (terms start in years divisible by 4). */
export const termOfYear = (y: number) => { const s = y - (y % 4); return `${s}-${s + 3}`; };

// ---------------------------------------------------------------- stages
// data/processed/bill_stages.csv and bill_stage_events.csv, built by pipeline/stages.py:
// where each bill is now, and the first date it reached each stage.
export interface BillStage {
  stage: string; stage_date: string; committee_ids: string[]; reached: string[]; skipped: string[];
  on_agenda_date: string; on_agenda_meeting_id: string; n_unlabeled: number;
}
let stageCache: Map<string, BillStage> | null = null;
let stageDates: Map<string, Map<string, string>> | null = null;
let committeeCache: Map<string, string> | null = null;
const split = (s: string) => (s ? s.split(";") : []);
export function stageOf(fn: string): BillStage | undefined {
  stageCache ??= new Map(readCsv(path.join(DATA_DIR, "data", "processed", "bill_stages.csv")).map((r) => [r.file_number, {
    stage: r.stage, stage_date: r.stage_date, committee_ids: split(r.committee_ids), reached: split(r.reached),
    skipped: split(r.skipped), on_agenda_date: r.on_agenda_date, on_agenda_meeting_id: r.on_agenda_meeting_id,
    n_unlabeled: Number(r.n_unlabeled || 0),
  }]));
  return stageCache.get(fn);
}
/** One row of bill_stage_events.csv. */
export interface StageStep { file_number: string; stage: string; date: string; body: string; detail: string; source: string; meeting_key: string }
let stepDates: Map<string, [string, string][]> | null = null;
let hearings: Map<string, [string, string][]> | null = null;
let stepsByMeeting: Map<string, StageStep[]> | null = null;
let meetingOfAction: Map<string, string> | null = null;
function loadSteps() {
  if (stageDates) return;
  stageDates = new Map(); stepDates = new Map(); hearings = new Map(); stepsByMeeting = new Map(); meetingOfAction = new Map();
  for (const r of readCsv(path.join(DATA_DIR, "data", "processed", "bill_stage_events.csv"))) {
    let m = stageDates.get(r.file_number);
    if (!m) stageDates.set(r.file_number, (m = new Map()));
    if (!m.has(r.stage) || r.date < m.get(r.stage)!) m.set(r.stage, r.date);
    if (r.stage === "referred" || r.stage === "reported" || r.stage === "first_reading" || r.stage === "final_passage_calendar") {
      const l = stepDates.get(r.file_number);
      if (l) l.push([r.stage, r.date]); else stepDates.set(r.file_number, [[r.stage, r.date]]);
    }
    if (r.stage === "hearing_held") {
      const l = hearings.get(r.file_number);
      if (l) l.push([r.date, r.detail]); else hearings.set(r.file_number, [[r.date, r.detail]]);
    }
    if (!r.meeting_key) continue;
    const step = r as unknown as StageStep;
    let list = stepsByMeeting.get(r.meeting_key);
    if (!list) stepsByMeeting.set(r.meeting_key, (list = []));
    list.push(step);
    meetingOfAction.set(`${r.file_number}|${r.date}|${r.body}`, r.meeting_key);
  }
}
/** First date the bill reached each stage. */
export function stageDatesOf(fn: string): Map<string, string> {
  loadSteps();
  return stageDates!.get(fn) ?? new Map();
}
/** Every time a bill was sent to committee, reported out or read on the floor, as [stage, date]: stageDatesOf has only the first. */
export function stepDatesOf(fn: string): [string, string][] { loadSteps(); return stepDates!.get(fn) ?? []; }
/** Every hearing step on record, as [date, Legistar's action]. A recessed meeting is one of them. */
export function hearingsOf(fn: string): [string, string][] { loadSteps(); return hearings!.get(fn) ?? []; }
/** Every bill step recorded at one meeting. */
export function stepsAt(key: string): StageStep[] { loadSteps(); return stepsByMeeting!.get(key) ?? []; }
/** The meeting a bill's action (date, Legistar body) was taken at, if it was taken at one. */
export function meetingOf(fn: string, date: string | undefined, body: string | undefined): string | undefined {
  loadSteps();
  return date ? meetingOfAction!.get(`${fn}|${date}|${body}`) : undefined;
}

/** data/processed/meeting_index.csv: every Council session and committee meeting back to 2000. */
export interface MeetingRec {
  meeting_key: string; date: string; body: string; body_slug: string; committee_ids: string[]; kind: "council" | "committee";
  legistar_meeting_ids: string[]; legistar_status: string; meeting_time: string; n_bills: number; n_steps: number;
  n_agenda_items: number; transcript_key: string; transcript_url: string; n_motions: string; sources: string[];
}
let meetingCache: MeetingRec[] | null = null;
export function meetingIndex(): MeetingRec[] {
  meetingCache ??= readCsv(path.join(DATA_DIR, "data", "processed", "meeting_index.csv")).map((r) => ({
    ...(r as unknown as MeetingRec), committee_ids: split(r.committee_ids), legistar_meeting_ids: split(r.legistar_meeting_ids),
    n_bills: Number(r.n_bills || 0), n_steps: Number(r.n_steps || 0), n_agenda_items: Number(r.n_agenda_items || 0), sources: split(r.sources),
  })).sort((a, b) => a.date.localeCompare(b.date) || a.meeting_key.localeCompare(b.meeting_key));
  return meetingCache;
}
/** "City Council session", "Finance", "Public Safety and Streets and Services (joint)". */
export function meetingName(m: MeetingRec): string {
  if (m.kind === "council") return "City Council session";
  if (!m.committee_ids.length) return bodyLabel(m.body);
  if (m.committee_ids.length === 1) return committeeFullName(m.committee_ids[0]);
  const names = m.committee_ids.map(committeeName);
  return `Joint hearing: ${names.slice(0, -1).join(", ")} and ${names.at(-1)}`;
}

// ---------------------------------------------------------------- committees
export interface CommitteeRec { committee_id: string; name: string; kind: string; former_names: string; note: string }
/** Every body in taxonomy/committees.csv that holds hearings: the Committee of the Whole, the standing and
 *  special committees, and two commissions. Not Council itself, its President or the Mayor. */
export function committees(): CommitteeRec[] {
  return (readCsv(path.join(DATA_DIR, "taxonomy", "committees.csv")) as unknown as CommitteeRec[])
    .filter((c) => !["council", "officer", "executive"].includes(c.kind));
}
/** The committees a bill was sent to that have a page. */
export function committeesOf(fn: string): string[] {
  committeePages ??= new Set(committees().map((c) => c.committee_id));
  return (stageOf(fn)?.committee_ids ?? []).filter((id) => committeePages!.has(id));
}
let committeePages: Set<string> | null = null;

const IN_COMMITTEE = new Set(["IN COMMITTEE", "HELD IN COMMITTEE"]);
const FINISHED = new Set(["enacted", "adopted", "lapsed", "filed", "withdrawn", "vetoed", "failed", "tabled"]);
/** cameUp: the last committee meeting that dealt with the bill or had it on its agenda. */
export interface CommitteeBill { bill: Bill; sent: string; stage: string; cameUp?: MeetingRec }
export interface CommitteeDocket {
  /** Still in committee and never at a meeting; came up at one but not reported out; out of committee, not finished.
   *  Legistar logs many hearings as a committee step with no action named, so any step at a committee meeting, a
   *  place on a past agenda, or the status "held in committee" counts as having come up. */
  waiting: CommitteeBill[]; cameUp: CommitteeBill[]; out: CommitteeBill[];
  /** Items from earlier Council terms that Legistar still lists as in committee. They died with their term. */
  stale: number;
}
let dockets: Map<string, CommitteeDocket> | null = null;
let lastAt: Map<string, MeetingRec> | null = null;
/** The last past committee meeting that dealt with a bill or had it on its agenda. Coming up is not the same as being
 *  heard: a bill is often listed, then held at its sponsor's request before anyone testifies. */
export function lastCommitteeMeeting(fn: string): MeetingRec | undefined {
  if (!lastAt) {
    lastAt = new Map();
    const today = new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York" }).format(new Date());
    // meetingIndex is in date order, so the last one wins
    for (const m of meetingIndex()) if (m.kind === "committee" && m.date < today) for (const s of stepsAt(m.meeting_key)) lastAt.set(s.file_number, m);
  }
  return lastAt.get(fn);
}
let heardCache: Set<string> | null = null;
/** Bills whose hearing Legistar leaves unlabeled but the transcript shows (data/transcript_heard.csv, checked by hand). */
export function heardInTranscript(fn: string): boolean {
  heardCache ??= new Set(readCsv(path.join(DATA_DIR, "data", "transcript_heard.csv")).map((r) => r.file_number));
  return heardCache.has(fn);
}
let heardAtCache: Set<string> | null = null;
/** Whether the transcript of one meeting shows a bill was heard there: it was read and checked by hand
 *  (data/transcript_heard.csv), or the committee took up a motion to send the bill out (data/processed/committee_votes.csv). */
export function heardAtTranscript(transcriptKey: string, fn: string): boolean {
  if (!heardAtCache) {
    heardAtCache = new Set(readCsv(path.join(DATA_DIR, "data", "transcript_heard.csv")).map((r) => `${r.transcript_key}|${r.file_number}`));
    for (const r of readCsv(path.join(DATA_DIR, "data", "processed", "committee_votes.csv")))
      if (r.file_number && /^(favorable|unfavorable|without_recommendation)/.test(r.motion)) heardAtCache.add(`${r.transcript_key}|${r.file_number}`);
  }
  return !!transcriptKey && heardAtCache.has(`${transcriptKey}|${fn}`);
}
/** What a committee has before it this Council term, each list oldest referral first. */
export function docketOf(id: string): CommitteeDocket {
  if (!dockets) {
    dockets = new Map();
    const term = termOfYear(Number(asOf().slice(0, 4)));
    for (const bill of getStore().bills) {
      const st = stageOf(bill.file_number);
      if (!st || FINISHED.has(st.stage)) continue;
      const status = (bill.status ?? "").toUpperCase(), inside = IN_COMMITTEE.has(status), cameUp = lastCommitteeMeeting(bill.file_number);
      const wasUp = !!cameUp || status === "HELD IN COMMITTEE" || st.reached.includes("hearing_held");
      for (const c of st.committee_ids) {
        if (!dockets.has(c)) dockets.set(c, { waiting: [], cameUp: [], out: [], stale: 0 });
        const d = dockets.get(c)!;
        if (termOfYear(filedYear(bill)) !== term) { if (inside) d.stale++; continue; }
        const row = { bill, sent: stageDatesOf(bill.file_number).get("referred") ?? filed(bill), stage: st.stage, cameUp };
        (inside ? (wasUp ? d.cameUp : d.waiting) : d.out).push(row);
      }
    }
    for (const d of dockets.values()) for (const l of [d.waiting, d.cameUp, d.out]) l.sort((a, b) => a.sent.localeCompare(b.sent));
  }
  return dockets.get(id) ?? { waiting: [], cameUp: [], out: [], stale: 0 };
}

/** One row of data/processed/bill_duration_summary.csv: how long bills took, for a group and a Council term. */
export interface DurationRow { n_bills: number; n_passed: number; to_hearing: number | null; to_pass: number | null }
let durations: Map<string, DurationRow> | null = null;
export function durationsFor(groupType: string, groupId: string, term: string): DurationRow | undefined {
  const num = (s: string) => (s === "" || s === undefined ? null : Number(s));
  durations ??= new Map(readCsv(path.join(DATA_DIR, "data", "processed", "bill_duration_summary.csv")).map((r) => [
    `${r.group_type}|${r.group_id}|${r.term}`,
    { n_bills: Number(r.n_bills), n_passed: Number(r.n_passed), to_hearing: num(r.median_days_to_hearing), to_pass: num(r.median_days_to_pass) },
  ]));
  return durations.get(`${groupType}|${groupId}|${term}`);
}

let committeeFull: Map<string, string> | null = null;
/** taxonomy/committees.csv: committee_id -> its name ("Committee on Finance"). */
export function committeeFullName(id: string): string {
  committeeFull ??= new Map(readCsv(path.join(DATA_DIR, "taxonomy", "committees.csv")).map((r) => [r.committee_id, r.name]));
  return committeeFull.get(id) ?? id;
}
/** taxonomy/committees.csv: committee_id -> short name ("Rules", "Streets and Services"). */
export function committeeName(id: string): string {
  committeeCache ??= new Map(readCsv(path.join(DATA_DIR, "taxonomy", "committees.csv"))
    .map((r) => [r.committee_id, r.committee_id === "whole" ? r.name : r.name.replace(/^(Special |Select )?(Investigating )?Committee (on|of) (the )?/i, "")]));
  return committeeCache.get(id) ?? id;
}
