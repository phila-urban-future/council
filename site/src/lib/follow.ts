// The wide alert feed: every bill, resolution and committee meeting, whatever it is about, with the ids a person could
// follow. alerts.ts keeps the narrower feed (housing and transportation bills). An
// event in both has the same id. Published as /alerts/all.json, in a format shared with CPUF's Pennsylvania site.
// Everything here is read from data/processed/events.csv and the records; only `topics` is matched by computer.
import path from "node:path";
import { type Bill, type RollCall, DATA_DIR, bodyLabel, fmtDate, getStore, meetingIndex, readCsv, seatOf } from "./data";
import { type EventKind, cpufTagsOf, seenLate } from "./alerts";

export type FollowKind = EventKind | "referred" | "hearing_held" | "hearing_recessed" | "hearing_cancelled" | "amended"
  | "failed" | "withdrawn" | "tabled" | "meeting_scheduled" | "meeting_changed" | "meeting_off" | "came_up";
export interface FollowEvent {
  id: string;
  date: string;
  /** When the record first showed it (UTC). */
  seen: string;
  /** In the record when tracking began: history, never to be sent as news. */
  baseline: boolean;
  kind: FollowKind;
  title: string;
  about: string;
  path: string;
  /** The official record, on phila.legistar.com. Absent on a meeting the record has no link for. */
  source_url?: string;
  /** CPUF issue and flag ids; empty for most bills. */
  topics: string[];
  /** The lead sponsor's district; empty for an at-large member. */
  places: string[];
  /** The lead sponsor. */
  people: string[];
  cosponsors: string[];
  /** The bill or resolution, e.g. "council/260979". Absent on a meeting. */
  bill?: string;
  /** On a meeting that was moved or called off: what was on its agenda. */
  bills?: string[];
  /** Committees where it happened, e.g. "phl-council-committee-rules". */
  committees: string[];
  /** Legistar's kind of item, so ceremonial resolutions can be left out. */
  work_kind?: string;
  tally?: string;
  /** The roll call in /alerts/votes.json, which has each member's vote. */
  roll_call?: string;
  weight: number;
}
export const committeeId = (id: string) => `phl-council-committee-${id}`;

/** events.csv type -> kind, weight and the words after "Bill 260979". `w` is the committee's name. */
const KINDS: Record<string, [FollowKind, number, (w: string, on: string) => string]> = {
  introduced: ["introduced", 1, () => "introduced"],
  referred: ["referred", 1, (w) => (w ? `sent to ${w}` : "sent to committee")],
  hearing_noticed: ["hearing_scheduled", 3, (w) => `: hearing notice sent${w ? ` by ${w}` : ""}`],
  hearing_held: ["hearing_held", 1, (w, on) => `heard${w ? ` in ${w}` : ""}${on}`],
  hearing_recessed: ["hearing_recessed", 1, (w, on) => `: hearing recessed${w ? ` in ${w}` : ""}${on}`],
  hearing_cancelled: ["hearing_cancelled", 3, (w) => `: hearing canceled or postponed${w ? ` in ${w}` : ""}`],
  amended: ["amended", 1, (w) => `amended${w ? ` in ${w}` : ""}`],
  reported: ["out_of_committee", 2, (w) => `out of ${w || "committee"}`],
  reported_unfavorably: ["out_of_committee", 2, (w) => `out of ${w || "committee"} with an unfavorable report`],
  reported_without_recommendation: ["out_of_committee", 2, (w) => `out of ${w || "committee"} without a recommendation`],
  failed: ["failed", 4, (w) => `failed in ${w || "Council"}`],
  signed: ["signed", 5, () => "signed by the Mayor"],
  mayor_no_action: ["signed", 5, () => "became law without the Mayor's signature"],
  vetoed: ["vetoed", 5, () => "vetoed"],
  withdrawn: ["withdrawn", 2, () => "withdrawn"],
  tabled: ["tabled", 2, () => "tabled"],
};

/** Changes to a meeting already announced: kind, weight and the words after its name. */
const CHANGES: Record<string, [FollowKind, number, string]> = {
  meeting_moved: ["meeting_changed", 3, "moved"], meeting_relocated: ["meeting_changed", 2, "has a new location"],
  meeting_restored: ["meeting_changed", 3, "is back on"], meeting_canceled: ["meeting_off", 3, "canceled"],
  meeting_postponed: ["meeting_off", 3, "postponed"], meeting_removed: ["meeting_off", 3, "taken off the calendar"],
};

const voteId = (fn: string, rc: RollCall) => `council/${fn}/vote/${rc.history_url.match(/[?&]ID=(\d+)/i)?.[1] ?? rc.date}`;
/** The roll call behind an event: the one taken that day with the same tally. */
function voteOf(b: Bill, r: Record<string, string>): { roll_call?: string } {
  const hits = r.tally ? (b.roll_calls ?? []).filter((rc) => rc.date === r.event_date && rc.tally === r.tally) : [];
  return hits.length === 1 ? { roll_call: voteId(b.file_number, hits[0]) } : {};
}

/** Every roll call of the `days` before the newest event, with each member's vote. Committees almost always vote by
 *  voice, so nearly all are at Council. */
export function followVotes(days: number) {
  const { cutoff } = windowOf(alertRows(), days);
  return getStore().bills.flatMap((b) => (b.roll_calls ?? []).filter((rc) => rc.date >= cutoff && Object.keys(rc.votes).length).map((rc) => {
    const votes: Record<string, string[]> = {};
    for (const [id, v] of Object.entries(rc.votes)) (votes[v] ??= []).push(id);
    return { id: voteId(b.file_number, rc), date: rc.date, bill: `council/${b.file_number}`, tally: rc.tally ?? "", vote_url: rc.history_url, votes };
  })).sort((x, y) => y.date.localeCompare(x.date) || x.id.localeCompare(y.id));
}

const alertRows = () => readCsv(path.join(DATA_DIR, "data", "processed", "events.csv")).filter((r) => r.alert === "1" && r.event_date);
function windowOf(rows: Record<string, string>[], days: number): { newest: string; cutoff: string } {
  // Count back from the newest day anything was first seen (agendas can be dated ahead).
  const newest = rows.filter((r) => r.baseline !== "1").map((r) => r.first_seen_utc.slice(0, 10)).sort().at(-1) ?? "1970-01-01";
  return { newest, cutoff: new Date(Date.parse(`${newest}T00:00:00Z`) - days * 864e5).toISOString().slice(0, 10) };
}


/** Every event in the `days` before the newest one, newest first. */
export function followEvents(days: number): { newest: string; events: FollowEvent[] } {
  const rows = alertRows();
  const { newest, cutoff } = windowOf(rows, days);
  const { billsByNumber, members, meetings: records } = getStore();
  const byId = new Map(records.map((m) => [m.meeting_id, m]));
  const known = new Map(readCsv(path.join(DATA_DIR, "taxonomy", "committees.csv")).map((r) => [r.committee_id, r.kind]));
  const bodies = new Map(readCsv(path.join(DATA_DIR, "taxonomy", "committee_names.csv")).map((r) => [r.body_name,
    r.committee_ids.split(";").filter((id) => known.has(id) && !["council", "officer", "executive"].includes(known.get(id)!))]));
  const meetings = new Map(meetingIndex().flatMap((m) => m.legistar_meeting_ids.map((id) => [id, m] as const)));

  const out: FollowEvent[] = [];
  // The hourly agenda watch and the harvest each record an introduction. The first one seen is the news.
  const intro = new Map<string, FollowEvent>();
  for (const r of rows) {
    const baseline = r.baseline === "1";
    if (r.event_date < cutoff && (baseline || r.first_seen_utc.slice(0, 10) < cutoff)) continue;
    const at = bodies.get(r.body) ?? [];
    const on = ` on ${fmtDate(r.event_date)}`;
    const late = seenLate(r);
    const stamp = { id: `council/${r.event_id}`, date: r.event_date, seen: r.first_seen_utc, baseline };

    if (!r.file_number) {
      const change = CHANGES[r.event_type];
      if (!change && r.event_type !== "meeting_scheduled" && r.event_type !== "agenda_posted") continue;
      if (late) continue;
      const session = r.body === "CITY COUNCIL";
      const who = session ? "Council session" : bodyLabel(r.body);
      const page = meetings.get(r.meeting_id);
      const official = byId.get(r.meeting_id)?.detail_url;
      const source = official ? { source_url: official } : {};
      if (change) {
        const [kind, weight, words] = change;
        // A moved meeting reads "City Council session moved to Jan 21, 2027, 10:00 AM"; the detail keeps where it was.
        const to = r.event_type === "meeting_moved" ? r.detail.split(" -> ")[1] ?? "" : "";
        const time = to.slice(11);
        out.push({ ...stamp, kind, title: to ? `${who} moved to ${fmtDate(to.slice(0, 10))}${time ? `, ${time}` : ""}` : `${who}${on} ${words}`,
          about: r.detail, path: page ? `/meetings/${page.meeting_key}/` : "/agendas/", ...source, topics: [], places: [], people: [], cosponsors: [],
          bills: [...new Set((byId.get(r.meeting_id)?.items ?? []).map((i) => i.file_number).filter((n) => billsByNumber.has(n)))].map((n) => `council/${n}`),
          committees: (session ? ["council"] : at).map(committeeId), weight });
        continue;
      }
      out.push({ ...stamp, kind: r.event_type, title: r.event_type === "agenda_posted" ? `Agenda posted: ${who}${on}` : `Meeting scheduled: ${who}${on}`,
        about: r.detail, path: page ? `/meetings/${page.meeting_key}/` : at[0] ? `/committees/${at[0]}/` : "/agendas/",
        ...source, topics: [], places: [], people: [], cosponsors: [], committees: (session ? ["council"] : at).map(committeeId), weight: 2 });
      continue;
    }
    // A number the agenda watch saw before the harvest has no page yet; it comes through once the bill is in the record.
    const b = billsByNumber.get(r.file_number);
    if (!b) continue;
    const resolution = /Resolution/i.test(b.type);
    const label = `${resolution ? "Resolution" : /communication/i.test(b.type) ? "Communication" : "Bill"} ${b.file_number}`;
    const council = r.body === "CITY COUNCIL";
    const where = council || !at.length ? "" : bodyLabel(r.body);
    let kind: FollowKind, weight: number, title: string;
    let committees = at;
    if (r.event_type === "on_agenda" && late) {
      [kind, weight] = ["came_up", 1];
      title = `${label} came up at ${council ? "Council" : bodyLabel(r.body)}${on}`;
    } else if (r.event_type === "on_agenda") {
      [kind, weight] = council ? ["agenda_posted", 2] : ["hearing_scheduled", 3];
      title = council ? `${label} on Council's agenda${on}` : `${label} on the ${bodyLabel(r.body)} agenda${on}`;
    } else if (r.event_type === "passed" || r.event_type === "veto_overridden") {
      [kind, weight] = ["passed", 4];
      title = r.event_type === "passed" ? `${label} ${resolution ? "adopted" : "passed"} by Council` : `Council overrode the veto of ${label}`;
    } else {
      const k = KINDS[r.event_type];
      if (!k) continue;
      [kind, weight] = k;
      let name = where;
      // Council does the referring; the bill says where it went.
      if (r.event_type === "referred") { committees = bodies.get(b.committee ?? "") ?? []; name = committees.length ? bodyLabel(b.committee) : ""; }
      const words = k[2](name, on);
      title = `${label}${words.startsWith(":") ? "" : " "}${words}`;
    }
    const prime = b.prime_sponsor ? members.get(b.prime_sponsor) : undefined;
    const seat = prime ? seatOf(prime, r.event_date) : undefined;
    const e: FollowEvent = { ...stamp, kind, title, about: b.title ?? "", path: `/bills/${b.file_number}/`, source_url: b.url, topics: cpufTagsOf(b.file_number),
      places: seat?.kind === "district" ? [`phl-council-${seat.n}`] : [], people: b.prime_sponsor ? [b.prime_sponsor] : [],
      cosponsors: (b.sponsors ?? []).filter((s) => s.role === "co").map((s) => s.member_id), bill: `council/${b.file_number}`,
      committees: committees.map(committeeId), work_kind: b.work_kind, ...(r.tally ? { tally: r.tally } : {}), ...voteOf(b, r), weight };
    if (kind !== "introduced") { out.push(e); continue; }
    const first = intro.get(b.file_number);
    if (!first || e.seen < first.seen) intro.set(b.file_number, e);
  }
  out.push(...intro.values());
  out.sort((a, b) => b.date.localeCompare(a.date) || b.weight - a.weight || a.id.localeCompare(b.id));
  return { newest, events: out };
}
