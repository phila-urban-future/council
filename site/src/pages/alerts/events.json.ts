// Alert events for the last 90 days, in the format CPUF's sites share: one record per thing that happened to a
// housing or transportation bill (introduced, a hearing or agenda, out of committee, passed, signed or vetoed),
// with the CPUF issues it is about. `baseline` events were in the record before tracking began: never news.
import type { APIRoute } from "astro";
import { allIssueEvents } from "../../lib/alerts";
import { freshness } from "../../lib/freshness";

const DAYS = 90;
export const GET: APIRoute = ({ site }) => {
  const base = import.meta.env.BASE_URL.replace(/\/$/, "");
  const root = new URL(`${base}/`, site ?? "https://phila-urban-future.github.io").href.replace(/\/$/, "");
  const all = allIssueEvents();
  // Count back from the newest past event (agendas can be dated ahead), so a rebuild of the same records is the same.
  const seen = all.filter((e) => !e.baseline).map((e) => e.seen.slice(0, 10)).filter(Boolean).sort();
  const newest = seen.at(-1) ?? "1970-01-01";
  const cutoff = new Date(Date.parse(newest + "T00:00:00Z") - DAYS * 864e5).toISOString().slice(0, 10);
  const events = all.filter((e) => e.date >= cutoff || (!e.baseline && e.seen.slice(0, 10) >= cutoff))
    .map(({ path, about, ...e }) => ({ ...e, summary: about, url: `${root}${path}` }));
  return new Response(JSON.stringify({ format: "cpuf-alerts/1", site: "council", license: "CC BY 4.0", ...freshness(), newest, events }),
    { headers: { "content-type": "application/json" } });
};
