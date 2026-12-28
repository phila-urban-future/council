// The last 90 days of events on every bill, resolution and committee meeting, with the ids a person could follow: a
// bill, a Councilmember (lead sponsor or co-sponsor), a district, a committee or a CPUF issue. See src/lib/follow.ts
// and docs/ALERT_FEEDS.md. `baseline` events were in the record before tracking began: never news.
import type { APIRoute } from "astro";
import { followEvents } from "../../lib/follow";
import { freshness } from "../../lib/freshness";

export const GET: APIRoute = ({ site }) => {
  const base = import.meta.env.BASE_URL.replace(/\/$/, "");
  const root = new URL(`${base}/`, site ?? "https://phila-urban-future.github.io").href.replace(/\/$/, "");
  const { newest, events } = followEvents(90);
  return new Response(JSON.stringify({ format: "cpuf-alerts/2", site: "council", license: "CC BY 4.0", ...freshness(), newest,
    events: events.map(({ path, about, ...e }) => ({ ...e, summary: about, url: `${root}${path}` })) }),
    { headers: { "content-type": "application/json" } });
};
