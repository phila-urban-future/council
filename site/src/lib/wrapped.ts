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
/** Bills passed at a session, and how many of those nobody voted no on, counted by hand from the captions on Council's
    meeting video. Shown only while the Clerk hasn't posted that session.
    2026-12-10: youtube.com/watch?v=AmkxXXxQnPY. 23 bills on the consent agenda and 15 on their own; 260965 passed 16-1. */
export const VIDEO_COUNTS: Record<string, { passed: number; clean: number }> = { "2026-12-10": { passed: 38, clean: 37 } };
/** Ceremonial items as a share of everything filed, over the same number of years in each term back to `since`. */
export function ceremonialShare(since: number) {
  const span = last - FROM, out: { label: string; share: number }[] = [];
  for (let y = since; y <= FROM; y += 4) {
    const list = getStore().bills.filter((b) => filedYear(b) >= y && filedYear(b) <= y + span && outputGroup(b));
    out.push({ label: span ? `${y}–${String(y + span).slice(2)}` : String(y), share: inGroup(list, "ceremonial").length / list.length });
  }
  return out;
}
/** Bills that change the text of the zoning code, by title: they name Title 14, the zoning code or a section numbered 14-.
 *  They sit inside the policy group. A bill that changes the map too is in the zoning group and counted there, so none counts twice. */
const ZONING_CODE = /\btitle 14\b|zoning and planning|zoning code|(\b(chapter|sections?)|§) ?14-\d/i;
export const isZoningCode = (b: Bill) => b.type === "Bill" && outputGroup(b) === "policy" && ZONING_CODE.test((b.title ?? "").replace(/\s+/g, " "));
/** Council passed it, then reconsidered the vote and hasn't passed it again (240427-AA). flowOf still calls these passed. */
const undone = (b: Bill) => {
  const latest = (re: RegExp) => (b.actions ?? []).filter((x) => x.date && re.test(x.action ?? "")).map((x) => x.date!).sort().at(-1) ?? "";
  return b.status !== "ENACTED" && latest(/RECONSIDERED/i) > latest(/PASSED/i);
};
/** Zoning code and zoning map bills this term, and whether this is the most code bills over the same number of years in
 *  any term since 2000. */
export function zoningBills() {
  const span = last - FROM, code = items().filter(isZoningCode), map = inGroup(items(), "zoning").filter((b) => b.type === "Bill");
  const done = (b: Bill) => passed(b) && !undone(b);
  const before: number[] = [];
  for (let y = 2000; y < FROM; y += 4) before.push(getStore().bills.filter((b) => filedYear(b) >= y && filedYear(b) <= y + span && isZoningCode(b)).length);
  return { code: code.length, codePassed: code.filter(done).length, map: map.length, mapPassed: map.filter(done).length, most: code.length > Math.max(...before) };
}
export const subjectOf = (b: Bill) => { const a = areaOf(b); return !a || a === "other" ? "" : areaName(a); };
