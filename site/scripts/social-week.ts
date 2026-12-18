// The week's Council in one JSON file, for the weekly "This week at Council" graphics.
// Usage (from site/): node scripts/social-week.ts 2026-12-07 > week.json   (any date in the week; weeks start Monday)
//        node scripts/social-week.ts 2026-12-07 --issue > body.md            (the weekly checklist for approval)
//        node scripts/social-week.ts --next                                  (Monday of the week of the next Council
//                                                                             session whose agenda is posted, or nothing)
// Picks: built environment first (CPUF's housing and transportation issues, Housing & land use and Transportation
// & streets bills, zoning map changes), then technology, then other policy bills. Routine and ceremonial items never
// lead. Labels come from summaries/summaries.csv (`short`) when there is one, else from the bill title.
import fs from "node:fs";
import path from "node:path";
import { DATA_DIR, OUTPUT_GROUPS, areaOf, bodyLabel, getStore, outputGroup, shortTitle, titleParts } from "../src/lib/data.ts";

const today = new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York" }).format(new Date());
const arg = process.argv[2] && !process.argv[2].startsWith("--") ? process.argv[2] : today;
const d = new Date(`${arg}T12:00:00Z`);
const mon = new Date(d.getTime() - ((d.getUTCDay() + 6) % 7) * 864e5).toISOString().slice(0, 10);
const sun = new Date(Date.parse(`${mon}T12:00:00Z`) + 6 * 864e5).toISOString().slice(0, 10);

const { meetings, billsByNumber, members } = getStore();
if (!meetings.length) { console.error(`No meetings found under ${DATA_DIR}: run this from site/ (or set PHL_DATA_DIR).`); process.exit(1); }
if (process.argv.includes("--next")) {
  const soon = new Date(Date.parse(`${today}T12:00:00Z`) + 7 * 864e5).toISOString().slice(0, 10);
  const next = meetings.filter((m) => m.body === "CITY COUNCIL" && m.status !== "canceled" && m.meeting_date >= today && m.meeting_date <= soon && (m.items?.length ?? 0) > 0)
    .sort((a, b) => a.meeting_date.localeCompare(b.meeting_date))[0];
  if (next) { const d0 = new Date(`${next.meeting_date}T12:00:00Z`); console.log(new Date(d0.getTime() - ((d0.getUTCDay() + 6) % 7) * 864e5).toISOString().slice(0, 10)); }
  process.exit(0);
}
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
  // Bills that only make "technical changes" rarely matter to a reader.
  const minor = /\bby making technical changes\b[^;]*$/i.test(title) && !/\b(by|to) (?!making technical|amending)\w+ing\b.*\bby making technical/i.test(title);
  const score = minor ? 0.5 : g === "zoning" ? 3 : policy && (built || tech) ? 4 : tech && g !== "ceremonial" && g !== "routine" ? 2 : policy ? 1 : 0;
  const [label, what] = titleParts(title, 80);
  const comm = /communication/i.test(it.type ?? "") || b?.work_kind === "communication";
  return { fn: it.file_number, group: comm ? "communication" : g ?? "", score, built, tech, section: it.section ?? "", sponsor: lastName(sponsor(it.sponsor, b)),
    label: short.get(it.file_number) ?? null, title, auto: what || label || "" };
}
// A draft label for the checklist when there is no summary yet: the rezoning's first two streets, or the title's
// short phrase. These are drafts for a person to fix in the issue, not labels to publish as is.
function draft(i: { group: string; title: string; auto: string }) {
  if (i.group === "zoning") {
    const m = /bounded by ([^,]+?)(?: Street| Avenue| Road| Boulevard| Lane| Drive)?, ([^,]+?)(?: Street| Avenue| Road| Boulevard| Lane| Drive)?[,. ]/i.exec(i.title);
    if (m) return `Rezoning near ${m[1].trim()} and ${m[2].trim()}`;
  }
  return shortTitle((i.auto || i.title).replace(/^[\s.,;:]+/, ""), 60).replace(/^./, (c) => c.toUpperCase());
}
// What a hearing is about: the subject of a "hold hearings" resolution, or the first few items heard.
function topic(items: ReturnType<typeof item>[]) {
  const r = items.find((i) => /hold (?:joint )?(?:public )?hearings?/i.test(i.title));
  if (r && items.length === 1) {
    const m = /hearings? (?:to (?:examine|investigate|explore|review)|examining|investigating|exploring|on|regarding|concerning|into)\s+(?:the )?(.+?)(?:,| and to | in order| in light|\.|$)/i.exec(r.title);
    if (m) return shortTitle(m[1].charAt(0).toUpperCase() + m[1].slice(1), 60);
  }
  return items.filter((i) => i.group !== "routine" && i.group !== "communication").slice(0, 3).map((i) => i.label ?? draft(i)).join("; ") || items.map((i) => i.label ?? draft(i)).slice(0, 2).join("; ");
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
// Highest score first; a bill with the same title as one already listed (a set of identical district bills) is dropped.
const rank = <T extends { score: number; fn: string; title: string }>(xs: T[]) => {
  const seen = new Set<string>();
  return [...xs].filter((i) => i.score > 0).sort((a, b) => b.score - a.score || a.fn.localeCompare(b.fn))
    .filter((i) => !seen.has(i.title) && !!seen.add(i.title));
};
const hearings = inWeek.filter((m) => m.body !== "CITY COUNCIL").map((m) => ({ date: m.meeting_date, time: m.meeting_time, body: bodyLabel(m.body),
  items: (m.items ?? []).map(item) }));
const out = {
  week: { mon, sun }, session: session ? { date: session.meeting_date, time: session.meeting_time, n: its.length } : null,
  counts: Object.fromEntries([...OUTPUT_GROUPS.map(([g]) => [g, its.filter((i) => i.group === g).length]), ["communication", its.filter((i) => i.group === "communication").length], ["", its.filter((i) => !i.group).length]]),
  final: { n: fp.length, held: fp.filter((i) => i.held).length, picks: rank(fp) },
  introduced: { n: intro.length, picks: rank(intro) },
  hearings,
};
if (!process.argv.includes("--issue")) console.log(JSON.stringify(out, null, 1));
else {
  // The checklist: checked lines are the picks, in the order they appear; edit any label in place. Lines are
  // "- [x] file number | label | sponsor" for bills and "- [x] date | committee | topic" for hearings.
  const line = (on: boolean, i: ReturnType<typeof item> & { held?: boolean }) =>
    `- [${on ? "x" : " "}] ${i.fn} | ${i.label ?? draft(i)} | ${i.sponsor}${i.held ? "  _(held over)_" : ""}${i.label ? "" : "  <!-- draft -->"}`;
  const seen = new Set<string>();
  const hs = hearings.filter((h) => h.items.length && !seen.has(h.date + h.items.map((i) => i.fn).join()) && seen.add(h.date + h.items.map((i) => i.fn).join()));
  const fin = out.final.picks.slice(0, 14), intr = out.introduced.picks.filter((i) => i.score >= 2).slice(0, 8);
  console.log([
    `<!-- social-week: ${mon} -->`,
    session ? `Council meets ${session.meeting_date} at ${session.meeting_time}: ${its.length} items, ${fp.length} up for a final vote (${out.final.held} held over from the last session), ${intro.length} introduced. ${hs.length} committee hearings this week.`
      : "No Council session this week.",
    "",
    "Check the items to feature, in the order to show them, and fix any label in place. Labels marked `draft` were cut from the bill title: rewrite them in plain words. Then add the **render** label to this issue.",
    "",
    "### Up for a final vote (up to 6; the first 3 go on the cover)",
    ...fin.map((i, k) => line(k < 6, i)),
    "",
    "### New bills (up to 4; none checked skips the slide)",
    ...intr.map((i, k) => line(k < 4 && i.score >= 3, i)),
    "",
    "### Hearings (up to 7)",
    ...hs.map((h, k) => `- [${k < 7 ? "x" : " "}] ${h.date} | ${h.body.replace(/^Committee on (the )?/, "").replace(/^Joint Committees on /, "")} | ${topic(h.items)}`),
  ].join("\n"));
}
