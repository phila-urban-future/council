// An RSS feed for one CPUF issue, a newer subject, or a whole group (housing, transportation): Council bills
// introduced, on a hearing or Council agenda, out of committee, passed, signed or vetoed. Feed readers, Slack's
// /feed and RSS-to-email services can all follow it.
import type { APIRoute } from "astro";
import { CPUF_GROUPS, cpufName, feedTags, issueEvents } from "../../lib/alerts";

export function getStaticPaths() {
  return feedTags().map((topic) => ({ params: { topic } }));
}
const esc = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
const LIMIT = 100;

export const GET: APIRoute = ({ params, site }) => {
  const tag = params.topic!;
  const name = (CPUF_GROUPS as Record<string, string>)[tag] ?? cpufName(tag);
  const base = import.meta.env.BASE_URL.replace(/\/$/, "");
  const root = new URL(`${base}/`, site ?? "https://phila-urban-future.github.io").href.replace(/\/$/, "");
  const self = `${root}/alerts/${tag}.xml`;
  const events = issueEvents(tag).slice(0, LIMIT);
  const items = events.map((e) => {
    const url = `${root}${e.path}`;
    // A record shows up in the harvest days after its date; the date it was first seen is when it was news.
    const when = e.baseline || !e.seen ? `${e.date}T12:00:00Z` : e.seen;
    return `<item><title>${esc(e.title)}</title><link>${esc(url)}</link><guid isPermaLink="false">${esc(e.id)}</guid>` +
      `<pubDate>${new Date(when).toUTCString()}</pubDate><description>${esc(`${e.about} (${e.topics.map(cpufName).join(", ")})`)}</description></item>`;
  }).join("");
  const xml = `<?xml version="1.0" encoding="UTF-8"?><rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>` +
    `<title>${esc(`Philadelphia City Council: ${name}`)}</title><link>${esc(`${root}/bills/`)}</link><atom:link href="${esc(self)}" rel="self" type="application/rss+xml"/>` +
    `<description>${esc(`Philadelphia City Council bills on ${name.toLowerCase()}: new bills, hearings and agendas, and bills that pass or are signed. From the Center for Philadelphia's Urban Future. Issues are matched by computer, so some are missed or wrong.`)}</description>` +
    `${items}</channel></rss>`;
  return new Response(xml, { headers: { "Content-Type": "application/rss+xml; charset=utf-8" } });
};
