// The week's Council in one JSON file, for the weekly "This week at Council" graphics.
// Usage (from site/): node scripts/social-week.ts 2026-12-07 > week.json   (any date in the week; weeks start Monday)
// Picks: built environment first (CPUF's housing and transportation issues, Housing & land use and Transportation
// & streets bills, zoning map changes), then technology, then other policy bills. Routine and ceremonial items never
// lead. Labels come from summaries/summaries.csv (`short`) when there is one, else from the bill title.
import fs from "node:fs";
import path from "node:path";
import { DATA_DIR, OUTPUT_GROUPS, areaOf, bodyLabel, getStore, outputGroup, shortTitle, titleParts } from "../src/lib/data.ts";

const arg = process.argv[2] ?? new Date().toISOString().slice(0, 10);
const d = new Date(`${arg}T12:00:00Z`);
const mon = new Date(d.getTime() - ((d.getUTCDay() + 6) % 7) * 864e5).toISOString().slice(0, 10);
const sun = new Date(Date.parse(`${mon}T12:00:00Z`) + 6 * 864e5).toISOString().slice(0, 10);

const { meetings, billsByNumber, members } = getStore();
const csv = (f: string) => { try { return fs.readFileSync(f, "utf8").trim().split("\n"); } catch { return []; } };
const issues = new Map(csv(path.join(DATA_DIR, "taxonomy", "bill_cpuf_issues.csv")).slice(1).map((l) => { const [fn, is] = l.split(","); return [fn, is]; }));
const short = new Map<string, string>();
for (const l of csv(path.join(DATA_DIR, "summaries", "summaries.csv")).slice(1)) { const m = /^"?(\d+)"?,("(?:[^"]|"")*"|[^,]*)/.exec(l); if (m) short.set(m[1], m[2].replace(/^"|"$/g, "").replace(/""/g, '"')); }
const TECH = /\b(technolog\w*|digital|online|internet|broadband|data|software|artificial intelligence|algorithm\w*|autonomous|automated|surveillance|camera\w*|drone\w*|cyber\w*|electronic|app-based|platform|e-?bike\w*|scooter\w*|crypto\w*|streaming)\b/i;

const sponsor = (s?: string, b?: { prime_sponsor?: string }) => (s || members.get(b?.prime_sponsor ?? "")?.full_name || "").replace(/^Councilmembers? /, "").replace(/^.*\bfor (?:Council President|Councilmember) /i, "").split(/,| and /)[0].trim();
// "Cindy Bass" -> "Bass", "Katherine Gilmore Richardson" -> "Gilmore Richardson", "Jeffery Young Jr." -> "Young".
const lastName = (full: string) => {
  const n = full.replace(/,?\s+(Jr|Sr|II|III)\.?$/, "").trim();
  const m = [...members.values()].find((x) => x.full_name === full || x.legistar_names?.includes(full));
  return m?.first_name && n.startsWith(m.first_name + " ") ? n.slice(m.first_name.length + 1).replace(/^[A-Z]\.\s+/, "") : m ? n.split(" ").pop()! : n;
};
function item(it: { file_number: string; title?: string; sponsor?: string; section?: string; type?: string }) {
  const b = billsByNumber.get(it.file_number);
  const g = b ? outputGroup(b) : null, area = b ? areaOf(b) : undefined, iss = issues.get(it.file_number) ?? "";
  const title = (b?.title ?? it.title ?? "").replace(/\s+/g, " ").trim();
  const policy = g === "policy";
  const built = iss !== "" || area === "housing_land" || area === "transport";
  const tech = TECH.test(title);
  const score = g === "zoning" ? 3 : policy && built ? 4 : policy && tech ? 3.5 : tech && g !== "ceremonial" && g !== "routine" ? 2 : policy ? 1 : 0;
  const [label, what] = titleParts(title, 80);
  const comm = /communication/i.test(it.type ?? "") || b?.work_kind === "communication";
  return { fn: it.file_number, group: comm ? "communication" : g ?? "", score, built, tech, section: it.section ?? "", sponsor: lastName(sponsor(it.sponsor, b)),
    label: short.get(it.file_number) ?? null, title, auto: what || label || "" };
}
const inWeek = meetings.filter((m) => m.meeting_date >= mon && m.meeting_date <= sun && m.status !== "canceled")
  .sort((a, b) => a.meeting_date.localeCompare(b.meeting_date));
const session = inWeek.find((m) => m.body === "CITY COUNCIL");
// Bills already up for final passage at the last session and held there: still waiting, but not this week's news.
const prev = meetings.filter((m) => m.body === "CITY COUNCIL" && m.meeting_date < mon && m.status !== "canceled")
  .sort((a, b) => b.meeting_date.localeCompare(a.meeting_date))[0];
const held = new Set((prev?.items ?? []).filter((i) => /final passage/i.test(i.section ?? "")).map((i) => i.file_number));
const its = session ? (session.items ?? []).map(item) : [];
const fp = its.filter((i) => /final passage/i.test(i.section)).map((i) => ({ ...i, held: held.has(i.fn), score: held.has(i.fn) ? i.score / 4 : i.score }));
const intro = its.filter((i) => /introduc/i.test(i.section) && i.group !== "communication");
const rank = (xs: typeof its) => [...xs].filter((i) => i.score > 0).sort((a, b) => b.score - a.score || a.fn.localeCompare(b.fn));
const hearings = inWeek.filter((m) => m.body !== "CITY COUNCIL").map((m) => ({ date: m.meeting_date, time: m.meeting_time, body: bodyLabel(m.body),
  items: (m.items ?? []).map(item) }));
console.log(JSON.stringify({
  week: { mon, sun }, session: session ? { date: session.meeting_date, time: session.meeting_time, n: its.length } : null,
  counts: Object.fromEntries([...OUTPUT_GROUPS.map(([g]) => [g, its.filter((i) => i.group === g).length]), ["communication", its.filter((i) => i.group === "communication").length], ["", its.filter((i) => !i.group).length]]),
  final: { n: fp.length, held: fp.filter((i) => i.held).length, picks: rank(fp) },
  introduced: { n: intro.length, picks: rank(intro) },
  hearings,
}, null, 1));
