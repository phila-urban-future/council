// How each Councilmember voted on every roll call of the last 90 days. Events in all.json point here by `roll_call`.
// See src/lib/follow.ts and docs/ALERT_FEEDS.md.
import type { APIRoute } from "astro";
import { followVotes } from "../../lib/follow";
import { freshness } from "../../lib/freshness";

export const GET: APIRoute = () => new Response(JSON.stringify({ format: "cpuf-votes/1", site: "council", license: "CC BY 4.0", ...freshness(), roll_calls: followVotes(90) }),
  { headers: { "content-type": "application/json" } });
