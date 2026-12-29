// node --test site/tests/*.test.ts     (Node 22.18 or later runs TypeScript as is)
import assert from "node:assert/strict";
import { test } from "node:test";
import { addDays, committeeClock, dayCount, daysBetween, longDate, nextMeeting, nextStep, phillyToday, recessedOnly, recessedThere } from "../src/lib/timing.ts";

const TODAY = "2026-12-29";
const step = (o: Partial<Parameters<typeof nextStep>[0]>) =>
  nextStep({ place: "waiting", zoning: false, today: TODAY, agendas: [], sessions: [], ...o });
const on = (date: string, off = false) => ({ date, off });

test("today is Philadelphia's date, not UTC's", () => {
  assert.equal(phillyToday(new Date("2026-12-30T03:00:00Z")), "2026-12-29"); // 10pm in winter
  assert.equal(phillyToday(new Date("2026-07-02T03:59:00Z")), "2026-07-01"); // 11:59pm in summer
  assert.equal(phillyToday(new Date("2026-07-02T04:00:00Z")), "2026-07-02");
});

test("days are counted across month ends, leap days and clock changes", () => {
  assert.equal(addDays("2026-12-29", 5), "2027-01-03");
  assert.equal(addDays("2028-02-28", 1), "2028-02-29");
  assert.equal(daysBetween("2026-03-07", "2026-03-09"), 2); // clocks go forward March 8
  assert.equal(daysBetween("2026-10-31", "2026-11-02"), 2); // and back November 1
  assert.equal(daysBetween("2025-06-12", "2026-12-29"), 565);
  assert.equal(dayCount(1), "1 day");
  assert.equal(dayCount(1027), "1,027 days");
  assert.equal(longDate("2027-01-03"), "January 3, 2027");
});

test("the clock runs from the day a bill was sent to committee", () => {
  assert.deepEqual(committeeClock({ inCommittee: true, filed: "2026-05-01", sent: ["2026-05-07"], left: [] }), { since: "2026-05-07", kind: "sent" });
});

test("with no referral on record, it runs from the filing date and says so", () => {
  assert.deepEqual(committeeClock({ inCommittee: true, filed: "2026-04-23", sent: [], left: [] }), { since: "2026-04-23", kind: "filed" });
  assert.deepEqual(committeeClock({ inCommittee: false, filed: "2024-03-14", sent: [], left: [] }), { since: "2024-03-14", kind: "unsent" });
});

test("a bill sent back to committee starts over (Bill 250648)", () => {
  assert.deepEqual(
    committeeClock({ inCommittee: true, filed: "2025-06-12", sent: ["2025-11-20", "2025-06-12"], left: ["2025-10-23", "2025-10-23"] }),
    { since: "2025-11-20", kind: "sent", firstSent: "2025-06-12" });
  // reported and sent back the same day
  assert.equal(committeeClock({ inCommittee: true, filed: "2025-01-01", sent: ["2025-01-05", "2025-03-06"], left: ["2025-03-06"] }).since, "2025-03-06");
});

test("a bill moved between committees keeps its first date", () => {
  assert.deepEqual(committeeClock({ inCommittee: true, filed: "2025-01-01", sent: ["2025-01-05", "2025-03-06"], left: [] }), { since: "2025-01-05", kind: "sent" });
});

test("a hearing needs 5 days' notice, 15 for zoning", () => {
  assert.deepEqual(step({}), { kind: "hearing", days: 5, earliest: "2027-01-03" });
  assert.deepEqual(step({ place: "cameup", zoning: true }), { kind: "hearing", days: 15, earliest: "2027-01-13" });
});

test("a bill already heard needs 3 days' notice of the committee's vote, zoning or not", () => {
  assert.deepEqual(step({ place: "heard", zoning: true }), { kind: "vote", days: 3, earliest: "2027-01-01" });
});

test("an agenda still to come replaces the estimate, today's included", () => {
  assert.deepEqual(step({ agendas: [on("2027-02-02"), on("2027-01-12")] }), { kind: "agenda", date: "2027-01-12" });
  assert.deepEqual(step({ agendas: [on(TODAY)] }), { kind: "agenda", date: TODAY });
});

test("past and canceled agendas don't count", () => {
  assert.equal(step({ agendas: [on("2026-12-10")] })!.kind, "hearing");
  assert.equal(step({ agendas: [on("2027-01-12", true)] })!.kind, "hearing");
  assert.deepEqual(step({ agendas: [on("2027-01-12", true), on("2027-01-26")] }), { kind: "agenda", date: "2027-01-26" });
});

test("a bill with no committee has no date", () => {
  assert.deepEqual(step({ place: "unsent" }), { kind: "send" });
});

test("floor steps wait for a posted session after the last one", () => {
  const sessions = [on("2026-12-10"), on("2027-01-21"), on("2027-01-14", true), on("2027-01-28")];
  assert.deepEqual(step({ place: "floor", stage: "reported", stageDate: "2026-12-02", sessions }), { kind: "first_reading", date: "2027-01-21" });
  assert.deepEqual(step({ place: "floor", stage: "final_passage_calendar", stageDate: "2026-12-03", sessions }), { kind: "final_vote", date: "2027-01-21" });
  // read for the first time at today's session: the second reading is another day
  assert.deepEqual(step({ place: "floor", stage: "first_reading", stageDate: "2027-01-21", today: "2027-01-21", sessions }), { kind: "final_vote", date: "2027-01-28" });
  assert.equal(nextMeeting(sessions, "2027-01-29"), undefined);
});

test("no session is made up when none is posted", () => {
  assert.deepEqual(step({ place: "floor", stage: "reported", stageDate: "2026-12-02", sessions: [on("2026-12-10")] }), { kind: "first_reading", date: "" });
});

test("a bill on the suspension calendar has to come off it first", () => {
  assert.equal(step({ place: "floor", stage: "final_passage_calendar", status: "IN COUNCIL - SUSPENSION CALENDAR" })!.kind, "off_suspension");
});

test("nothing for bills with the Mayor or finished", () => {
  assert.equal(step({ place: "mayor", agendas: [on("2027-01-12")] }), null);
  assert.equal(step({ place: "" }), null);
});

test("a recessed meeting is not shown as a completed hearing", () => {
  const sent = ["introduced", "referred", "committee_agenda", "hearing_held"];
  assert.equal(recessedOnly([["2026-12-02", "RECESSED"]], sent), "2026-12-02");
  assert.equal(recessedOnly([["2026-12-02", "RECESSED"], ["2026-11-17", "RECESSED"]], sent), "2026-12-02");
});

test("a recessed bill that was heard, or left committee, keeps its hearing", () => {
  const sent = ["introduced", "referred", "hearing_held"];
  assert.equal(recessedOnly([["2026-11-17", "RECESSED"], ["2026-12-02", "HEARING HELD"]], sent), "");
  assert.equal(recessedOnly([["2026-11-17", "RECESSED"]], [...sent, "reported"]), "");
  assert.equal(recessedOnly([["2026-11-17", "RECESSED"]], [...sent, "final_passage_calendar"]), "");
  assert.equal(recessedOnly([["2026-11-17", "RECESSED"]], sent, true), ""); // the transcript shows it was heard
  assert.equal(recessedOnly([], ["introduced", "referred"]), "");
});

test("a meeting page calls a bill recessed only from that meeting's own record", () => {
  const first: [string, string][] = [["hearing_held", "RECESSED"]], second: [string, string][] = [["hearing_held", "HEARING HELD"]];
  assert.equal(recessedThere(first), true);   // recessed at one meeting
  assert.equal(recessedThere(second), false); // and heard at a later one
  assert.equal(recessedThere([...first, ...second]), false); // Legistar often lists both on one day
  assert.equal(recessedThere([...first, ["reported", "REPORTED FAVORABLY"]]), false);
  assert.equal(recessedThere(first, true), false); // the transcript shows it was heard
  assert.equal(recessedThere([["referred", "Introduced and Referred"]]), false);
});
