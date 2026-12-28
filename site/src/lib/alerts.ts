// Alert events: what happened on a CPUF issue (housing and transportation), newest first. Read from the typed
// events in data/processed/events.csv (pipeline/events.py), for the bills in taxonomy/bill_cpuf_issues.csv
// (taxonomy/build_cpuf_issues.py). Published as /alerts/events.json, in a format shared with CPUF's Pennsylvania
// site so one reader can follow an issue in both places, and as one RSS feed per issue, /alerts/<issue>.xml.
import path from "node:path";
import { DATA_DIR, bodyLabel, fmtDate, getStore, readCsv, seatOf } from "./data";

export interface CpufIssue { id: string; group: "housing" | "transportation"; name: string }
export const CPUF_GROUPS = { housing: "Housing", transportation: "Transportation" } as const;
export const CPUF_FLAGS: Record<string, string> = {
  short_term_rentals: "Short-term rentals", data_centers: "Data centers", ai: "Artificial intelligence", broadband: "Broadband",
};

export type EventKind = "introduced" | "hearing_scheduled" | "agenda_posted" | "out_of_committee" | "passed" | "signed" | "vetoed";
export interface IssueEvent {
  /** Stable id for the feed's guid and for not sending twice. */
  id: string;
  date: string;
  /** When the record first showed it (UTC), from the agenda watch or the harvest. */
  seen: string;
  /** True for events already in the record when tracking began: history, never to be sent as news. */
  baseline: boolean;
  kind: EventKind;
  title: string;
  about: string;
  /** Site path below the base, e.g. "/bills/260520/". */
  path: string;
  /** The official record, on phila.legistar.com. */
  source_url: string;
  topics: string[];
  places: string[];
  people: string[];
  weight: number;
}

const WEIGHT: Record<EventKind, number> = { introduced: 1, agenda_posted: 2, out_of_committee: 2, hearing_scheduled: 3, passed: 4, signed: 5, vetoed: 5 };
const tax = path.join(DATA_DIR, "taxonomy");

const eastern = new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York" });
/** True when the record first showed an event after its own day. Agendas and extra items are sometimes recorded after
 *  the meeting: too late to announce as upcoming. */
export const seenLate = (r: Record<string, string>) => !!r.first_seen_utc && eastern.format(new Date(r.first_seen_utc)) > r.event_date;

let cache: { issues: CpufIssue[]; bills: Map<string, string[]>; events: IssueEvent[] } | null = null;
function load() {
  if (cache) return cache;
  const issues = readCsv(path.join(tax, "cpuf_issues.csv")).map((r) => ({ id: r.issue_id, group: r.group as CpufIssue["group"], name: r.name }));
  const bills = new Map(readCsv(path.join(tax, "bill_cpuf_issues.csv")).map((r) => [r.file_number, [...r.issues.split(";"), ...r.flags.split(";")].filter(Boolean)]));
  const { billsByNumber, members } = getStore();
  const events: IssueEvent[] = [];
  // The hourly agenda watch and the harvest each record an introduction. The first one seen is the news.
  const intro = new Map<string, IssueEvent>();
  for (const r of readCsv(path.join(DATA_DIR, "data", "processed", "events.csv"))) {
    const topics = bills.get(r.file_number);
    if (!topics || r.alert !== "1") continue;
    const b = billsByNumber.get(r.file_number);
    if (!b) continue;
    const council = r.body === "CITY COUNCIL";
    const where = bodyLabel(r.body);
    const label = `${/Resolution/.test(b.type) ? "Resolution" : "Bill"} ${b.file_number}`;
    const on = r.event_date ? ` on ${fmtDate(r.event_date)}` : "";
    let kind: EventKind, title: string;
    switch (r.event_type) {
      case "introduced": kind = "introduced"; title = `${label} introduced`; break;
      case "hearing_noticed": kind = "hearing_scheduled"; title = `Hearing set for ${label}${where && !council ? ` in ${where}` : ""}`; break;
      case "on_agenda": kind = council ? "agenda_posted" : "hearing_scheduled";
        title = council ? `${label} on Council's agenda${on}` : `${label} on the ${where} agenda${on}`; break;
      case "reported": kind = "out_of_committee"; title = `${label} out of committee`; break;
      case "passed": kind = "passed"; title = `${label} ${/Resolution/.test(b.type) ? "adopted" : "passed"} by Council`; break;
      case "veto_overridden": kind = "passed"; title = `Council overrode the veto of ${label}`; break;
      case "signed": kind = "signed"; title = `${label} signed by the Mayor`; break;
      case "vetoed": kind = "vetoed"; title = `${label} vetoed`; break;
      case "mayor_no_action": kind = "signed"; title = `${label} became law without the Mayor's signature`; break;
      default: continue;
    }
    if (!r.event_date) continue;
    // Agenda items from before tracking began are kept as history: they are never sent.
    if (r.event_type === "on_agenda" && r.baseline !== "1" && seenLate(r)) continue;
    const prime = b.prime_sponsor ? members.get(b.prime_sponsor) : undefined;
    const seat = prime ? seatOf(prime, r.event_date) : undefined;
    const e: IssueEvent = {
      id: `council/${r.event_id}`, date: r.event_date, seen: r.first_seen_utc, baseline: r.baseline === "1", kind, title,
      about: b.title ?? "", path: `/bills/${b.file_number}/`, source_url: b.url, topics,
      places: seat?.kind === "district" ? [`phl-council-${seat.n}`] : [], people: b.prime_sponsor ? [b.prime_sponsor] : [], weight: WEIGHT[kind],
    };
    if (kind !== "introduced") { events.push(e); continue; }
    const first = intro.get(b.file_number);
    if (!first || e.seen < first.seen) intro.set(b.file_number, e);
  }
  events.push(...intro.values());
  const order: Record<EventKind, number> = { signed: 0, vetoed: 0, passed: 1, hearing_scheduled: 2, agenda_posted: 3, out_of_committee: 4, introduced: 5 };
  events.sort((a, b) => b.date.localeCompare(a.date) || order[a.kind] - order[b.kind] || a.id.localeCompare(b.id));
  cache = { issues, bills, events };
  return cache;
}

export const cpufIssues = () => load().issues;
export const cpufName = (id: string) => load().issues.find((i) => i.id === id)?.name ?? CPUF_FLAGS[id] ?? id;
export const allIssueEvents = () => load().events;
/** The CPUF issues and flags on one bill (empty when it has none). */
export const cpufTagsOf = (fileNumber: string): string[] => load().bills.get(fileNumber) ?? [];
export const cpufBillNumbers = () => [...load().bills.keys()];
/** Events for one issue or flag id, or for a group ("housing", "transportation"). */
export function issueEvents(tag: string): IssueEvent[] {
  const group = cpufIssues().filter((i) => i.group === tag).map((i) => i.id);
  const want = new Set(group.length ? group : [tag]);
  return allIssueEvents().filter((e) => e.topics.some((t) => want.has(t)));
}
/** Every feed: the two groups, each issue, and the newer subjects. */
export const feedTags = () => [...Object.keys(CPUF_GROUPS), ...cpufIssues().map((i) => i.id), ...Object.keys(CPUF_FLAGS)];
