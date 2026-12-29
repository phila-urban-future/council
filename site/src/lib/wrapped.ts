// The rules and counts behind /wrapped/: the current Council term so far, everything filed since it began.
// Groups come from outputGroup() and where a bill stands from flowOf(), the same rules as the Stats pages, so the
// two can't disagree.
import { areaName, areaOf, asOf, filedYear, getStore, outputGroup, type Bill, type OutputGroup } from "./data";
import { flowOf } from "./stats";

const last = Number(asOf().slice(0, 4));
export const FROM = last - (last % 4);
export const LABEL = last === FROM ? String(FROM) : `${FROM}–${String(last).slice(2)}`;

/** Everything filed this term except communications, which come from the administration. Oldest first. */
export const items = () => getStore().bills.filter((b) => filedYear(b) >= FROM && outputGroup(b)).reverse();
export const inGroup = (list: Bill[], g: OutputGroup) => list.filter((b) => outputGroup(b) === g);
/** Policy bills that can be placed. As on Stats, a bill with no readable history isn't guessed at. */
export const policyBills = (list: Bill[]) => inGroup(list, "policy").filter((b) =>
  b.type === "Bill" && !(flowOf(b) === "unsent" && !(b.actions ?? []).some((a) => a.action)));
export const passed = (b: Bill) => ["law", "passed"].includes(flowOf(b));
/** Where a policy bill that hasn't passed is, earliest stop first. */
export const STOPS = [
  ["unsent", "Council President hasn't sent it to a committee"], ["unheard", "Committee hasn't held a hearing"],
  ["heard", "Committee held a hearing but hasn't approved it"], ["reported", "Committee approved it but Council hasn't passed it"],
] as const;

/** Recorded votes on bills this term. */
export function billVotes() {
  const rcs = items().filter((b) => b.type === "Bill").flatMap((b) => b.roll_calls ?? []);
  const noes = (r: (typeof rcs)[number]) => Object.values(r.votes).filter((v) => v === "Nays").length;
  const ayes = (r: (typeof rcs)[number]) => Object.values(r.votes).filter((v) => v === "Ayes").length;
  return { n: rcs.length, clean: rcs.filter((r) => !noes(r)).length, lost: rcs.filter((r) => noes(r) >= ayes(r)).length, through: rcs.map((r) => r.date).sort().at(-1) };
}
/** Council sessions held after `through` whose results the Clerk hasn't posted. Until the minutes are final, Legistar
    lists a session's items with no action, so a session counts only while every one of its actions is blank. */
export function unpostedSessions(through = "", today = new Date().toISOString().slice(0, 10)): string[] {
  const posted = new Map<string, boolean>();
  for (const b of getStore().bills) for (const a of b.actions ?? []) {
    if (a.body !== "CITY COUNCIL" || !a.date || a.date <= through || a.date >= today) continue;
    posted.set(a.date, !!a.action || !!posted.get(a.date));
  }
  return [...posted].filter(([, done]) => !done).map(([d]) => d).sort();
}
/** Ceremonial items as a share of everything filed, over the same number of years in each term back to `since`. */
export function ceremonialShare(since: number) {
  const span = last - FROM, out: { label: string; share: number }[] = [];
  for (let y = since; y <= FROM; y += 4) {
    const list = getStore().bills.filter((b) => filedYear(b) >= y && filedYear(b) <= y + span && outputGroup(b));
    out.push({ label: span ? `${y}–${String(y + span).slice(2)}` : String(y), share: inGroup(list, "ceremonial").length / list.length });
  }
  return out;
}
export const subjectOf = (b: Bill) => { const a = areaOf(b); return !a || a === "other" ? "" : areaName(a); };
