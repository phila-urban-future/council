// The record behind lib/timing.ts: each unfinished bill's place, committee clock and next step, and the Planning
// Commission's decisions. Kept apart from timing.ts so the browser never loads this file.
import path from "node:path";
import { DATA_DIR, type Bill, type Meeting, getStore, offLabel, readCsv, stageOf, stepDatesOf } from "./data";
import { placeOf } from "./stats";
import { type Clock, type ClockKind, type Next, type Place, committeeClock, nextStep, phillyToday } from "./timing";

const LEFT = ["reported", "first_reading", "final_passage_calendar"];
const IN_COMMITTEE = new Set<Place>(["waiting", "cameup", "heard"]);

/** Council's rules set a longer notice for "zoning bills" without defining them. Here: a change to the zoning map, or to
 *  the Zoning Code (Title 14 of The Philadelphia Code). */
export const isZoningBill = (b: Bill): boolean =>
  b.work_kind === "zoning_map" || (b.code_sections ?? []).some((c) => c.title_num === "14");

/** The committee clock for an unfinished item from this Council term that isn't out of committee. */
export function clockOf(b: Bill, place: Place = placeOf(b)): Clock | undefined {
  if (place !== "unsent" && !IN_COMMITTEE.has(place)) return undefined;
  const steps = stepDatesOf(b.file_number);
  return committeeClock({
    inCommittee: IN_COMMITTEE.has(place),
    filed: b.file_created ?? `${b.year}-01-01`,
    sent: steps.filter(([s]) => s === "referred").map(([, d]) => d),
    left: steps.filter(([s]) => LEFT.includes(s)).map(([, d]) => d),
  });
}
/** One letter for the bills list's index. */
export const CLOCK_CODE: Record<ClockKind, string> = { sent: "s", filed: "f", unsent: "u" };

export interface BillTiming {
  place: Place; clock?: Clock; next: Next | null; zoning: boolean;
  /** The posted meeting the bill is listed for, and one still to come that was called off. */
  agenda?: Meeting; calledOff?: Meeting;
  /** Its last committee meeting was recessed, and no hearing is on record. */
  recessed: boolean;
}
export function timingOf(b: Bill): BillTiming | undefined {
  const place = placeOf(b);
  if (!place || place === "mayor") return undefined;
  const today = phillyToday(), st = stageOf(b.file_number), zoning = isZoningBill(b);
  const listed = (getStore().agendaFor.get(b.file_number) ?? []).map(({ meeting }) => meeting);
  const dated = (m: Meeting) => ({ date: m.meeting_date, off: !!offLabel(m.status), meeting: m });
  let next = nextStep({
    place, zoning, today, agendas: listed.map(dated),
    sessions: getStore().meetings.filter((m) => m.body === "CITY COUNCIL").map(dated),
    stage: st?.stage, stageDate: st?.stage_date, status: b.status,
  });
  // The rules worked out here are for bills. A resolution shows only a date on a posted agenda.
  if (b.type !== "Bill" && next?.kind !== "agenda") next = null;
  const at = (off: boolean) => listed.filter((m) => m.meeting_date >= today && !!offLabel(m.status) === off)
    .sort((x, y) => x.meeting_date.localeCompare(y.meeting_date))[0];
  const clock = clockOf(b, place);
  if (!clock && !next) return undefined;
  const inside = (b.actions ?? []).filter((a) => a.date && a.action && /^(Joint )?Committee/i.test(a.body ?? ""))
    .sort((x, y) => x.date!.localeCompare(y.date!)).pop();
  return {
    place, clock, next, zoning, agenda: next?.kind === "agenda" ? at(false) : undefined, calledOff: at(true),
    recessed: place === "cameup" && /RECESSED/i.test(inside?.action ?? ""),
  };
}

/** One row of data/processed/planning_commission.csv (pipeline/planning_commission.py). */
export interface CommissionDecision {
  file_number: string; decision: "approved" | "approved_with_conditions" | "not_approved" | "extended" | "held" | "scheduled";
  commission_date: string; expected_date: string;
  basis: "vote" | "administrative" | "in_accord" | "listed_45_day" | ""; moved_by: string; seconded_by: string;
  tally: string; minutes_note: string; minutes_url: string;
  letter_file: string; letter_date: string; letter_date_kind: "letter" | "filed" | ""; letter_note: string; letter_url: string;
  testimony_key: string; testimony_date: string; testimony_quote: string; testimony_url: string;
  disagreement: string;
}
let commission: Map<string, CommissionDecision[]> | null = null;
/** The Planning Commission's decisions on a bill, oldest first. An amended copy (-A) shows its original's: the
 *  sources name bills without the -A. */
export function commissionOn(fn: string): CommissionDecision[] {
  if (!commission) {
    commission = new Map();
    for (const r of readCsv(path.join(DATA_DIR, "data", "processed", "planning_commission.csv")) as unknown as CommissionDecision[]) {
      const list = commission.get(r.file_number);
      if (list) list.push(r); else commission.set(r.file_number, [r]);
    }
  }
  return commission.get(fn.replace(/-A+$/, "")) ?? [];
}
