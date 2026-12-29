// How long a bill has been in committee, and the earliest date for its next step under Council's rules.
// Only date arithmetic here, with nothing imported, so the build, the browser and the tests (site/tests/timing.test.ts)
// all run the same code. The data comes from lib/clock.ts. Rules and limits: docs/DATA_NOTES.md, "Bill timing".
//
// The rules are Council's for the 2024-2027 term, Resolution 240001:
//   IV.2   A hearing is advertised at least 5 days ahead, 15 for a zoning bill. It is held only at the principal
//          sponsor's request, approved in writing by the committee's chair and the Council President. The public
//          meeting where the committee votes is advertised at least 3 days ahead; one notice can cover both. Bills
//          reported from committee are advertised at least 5 days before final consideration.
//   VII.1  A bill is read on two separate days. First reading waits for the meeting after the one it is reported at,
//          unless Council suspends that rule.
//   XIV.1  A majority of all members can suspend any rule.
export const HEARING_NOTICE = 5;
export const ZONING_HEARING_NOTICE = 15;
export const VOTE_NOTICE = 3;

/** Today in Philadelphia, as YYYY-MM-DD. */
export const phillyToday = (now: Date = new Date()): string =>
  new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York", year: "numeric", month: "2-digit", day: "2-digit" }).format(now);

// Dates are calendar days, so they are counted in UTC, where no day is 23 or 25 hours long.
const utc = (iso: string) => Date.parse(`${iso.slice(0, 10)}T00:00:00Z`);
export const addDays = (iso: string, n: number): string => new Date(utc(iso) + n * 864e5).toISOString().slice(0, 10);
export const daysBetween = (from: string, to: string): number => Math.round((utc(to) - utc(from)) / 864e5);
export const longDate = (iso: string): string =>
  new Date(utc(iso)).toLocaleDateString("en-US", { timeZone: "UTC", month: "long", day: "numeric", year: "numeric" });
export const dayCount = (n: number): string => `${n.toLocaleString("en-US")} day${n === 1 ? "" : "s"}`;

/** sent: days since it was sent to committee. filed: it is in committee, but Legistar doesn't say since when, so days
 *  since it was filed. unsent: no committee on record, so days since it was filed. */
export type ClockKind = "sent" | "filed" | "unsent";
export interface Clock { since: string; kind: ClockKind; firstSent?: string }

/** When a bill's current stay in committee began. Sent more than once, the clock runs from the first time it was sent
 *  after it last left committee: a bill Council sends back starts over, and one passed between committees doesn't.
 *  `left` holds the dates it was reported out or read on the floor. */
export function committeeClock(o: { inCommittee: boolean; filed: string; sent: string[]; left: string[] }): Clock {
  if (!o.inCommittee) return { since: o.filed, kind: "unsent" };
  const sent = [...o.sent].sort();
  if (!sent.length) return { since: o.filed, kind: "filed" };
  const last = sent[sent.length - 1];
  const out = o.left.filter((d) => d <= last).sort().pop();
  const since = out === undefined ? sent[0] : sent.find((d) => d >= out)!;
  return since === sent[0] ? { since, kind: "sent" } : { since, kind: "sent", firstSent: sent[0] };
}

export interface MeetingDate { date: string; off: boolean }
/** The first meeting on or after `today` (or strictly after `after`) that hasn't been called off. */
export function nextMeeting<T extends MeetingDate>(meetings: T[], today: string, after = ""): T | undefined {
  return meetings.filter((m) => !m.off && m.date >= today && m.date > after).sort((a, b) => a.date.localeCompare(b.date))[0];
}

export type Place = "unsent" | "waiting" | "cameup" | "heard" | "floor" | "mayor" | "";
export type Next =
  /** On a posted agenda for a meeting still to come. */
  | { kind: "agenda"; date: string }
  /** Needs a notice first: `days` ahead, so `earliest` if it ran today. */
  | { kind: "hearing" | "vote"; days: number; earliest: string }
  /** Needs a Council session. `date` is the next one posted that the rules allow, or "" when none is posted. */
  | { kind: "first_reading" | "final_vote" | "off_suspension"; date: string }
  | { kind: "send" };

/** The next step for an unfinished bill, or null when Council's rules don't set one (with the Mayor, or finished). */
export function nextStep(o: {
  place: Place; zoning: boolean; today: string;
  /** The bill's own agenda listings. */ agendas: MeetingDate[];
  /** Council sessions on the calendar. */ sessions: MeetingDate[];
  /** Floor bills: the current stage and its date, and Legistar's status. */ stage?: string; stageDate?: string; status?: string;
}): Next | null {
  if (o.place === "" || o.place === "mayor") return null;
  const listed = nextMeeting(o.agendas, o.today);
  if (listed) return { kind: "agenda", date: listed.date };
  if (o.place === "unsent") return { kind: "send" };
  if (o.place === "heard") return { kind: "vote", days: VOTE_NOTICE, earliest: addDays(o.today, VOTE_NOTICE) };
  if (o.place !== "floor") {
    const days = o.zoning ? ZONING_HEARING_NOTICE : HEARING_NOTICE;
    return { kind: "hearing", days, earliest: addDays(o.today, days) };
  }
  // On the floor, each step waits for a session after the last one.
  const date = nextMeeting(o.sessions, o.today, o.stageDate)?.date ?? "";
  if (/SUSPENSION CALENDAR/i.test(o.status ?? "")) return { kind: "off_suspension", date };
  return { kind: o.stage === "reported" ? "first_reading" : "final_vote", date };
}

const PAST_HEARING = ["reported", "first_reading", "final_passage_calendar", "passed"];
/** The date of an item's last recessed meeting, when that is all its hearing record shows; "" otherwise.
 *  pipeline/stages.py files a recessed meeting under hearing_held. Legistar's word doesn't say whether anyone testified.
 *  hearings: each hearing_held step as [date, Legistar's action]. */
export function recessedOnly(hearings: [string, string][], reached: string[], heardElsewhere = false): string {
  if (heardElsewhere || !hearings.length || reached.some((s) => PAST_HEARING.includes(s))) return "";
  if (!hearings.every(([, action]) => /^\s*RECESSED\b/i.test(action))) return "";
  return hearings.map(([d]) => d).sort().pop()!;
}

/** Whether one meeting's record of an item shows a recess and nothing more: no hearing held and not reported out there,
 *  and no transcript showing it was heard. atMeeting: the item's steps at that meeting as [stage, Legistar's action]. */
export function recessedThere(atMeeting: [string, string][], heardOnTranscript = false): boolean {
  const hearing = atMeeting.filter(([stage]) => stage === "hearing_held");
  return !heardOnTranscript && hearing.length > 0 && hearing.every(([, action]) => /^\s*RECESSED\b/i.test(action))
    && !atMeeting.some(([stage]) => stage === "reported");
}
