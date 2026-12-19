// Council bills worth a coalition's review, in the catalog format the Build Philly Now review tool reads
// (github.com/BuildPhillyNow/bpn-review: ref, kind, label, title, topic, facts; `space` says which group sees it).
// One entry per bill or resolution that is still pending, was filed since FROM, and carries a CPUF issue or flag.
// Left out: individual rezonings (zoning_map), ceremonial items, communications, land sales and contracts, which
// would bury the inbox. The review tool keeps its own state; this file only says what can be reviewed.
import type { APIRoute } from "astro";
import { getStore, memberName, shortTitle } from "../lib/data";
import { cpufBillNumbers, cpufName, cpufTagsOf } from "../lib/alerts";

const FROM = "2026-01-01";
const SKIP_KINDS = new Set(["zoning_map", "ceremonial", "communication", "land_disposition", "contract"]);
const OPEN = new Set(["pending", "in-or-held-committee"]);

export const GET: APIRoute = ({ site }) => {
  const base = import.meta.env.BASE_URL.replace(/\/$/, "");
  const root = new URL(`${base}/`, site ?? "https://phila-urban-future.github.io").href.replace(/\/$/, "");
  const { billsByNumber } = getStore();
  const items = cpufBillNumbers().flatMap((fn) => {
    const b = billsByNumber.get(fn);
    if (!b || SKIP_KINDS.has(b.work_kind) || !OPEN.has(b.outcome ?? "pending")) return [];
    const filed = b.file_created ?? `${b.year}-01-01`;
    if (filed < FROM) return [];
    const tags = cpufTagsOf(fn);
    const label = `${/Resolution/i.test(b.type) ? "Resolution" : "Bill"} ${b.file_number}`;
    const sponsors = (b.sponsors ?? []).slice().sort((x, y) => x.seq - y.seq).map((s) => memberName(s.member_id)).filter(Boolean);
    return [{
      ref: `phl-${b.file_number}`,
      space: "local",
      kind: "bill",
      label,
      title: `${label} — ${shortTitle(b.title, 110)}`,
      topic: tags[0] ?? "other",
      facts: {
        body: "Philadelphia City Council",
        status: b.status ?? "",
        stage: b.outcome ?? "pending",
        date: filed,
        ...(b.committee ? { committee: b.committee } : {}),
        ...(sponsors.length ? { sponsors: sponsors.join(", ") } : {}),
        issues: tags.map(cpufName).join("; "),
        description: (b.title ?? "").slice(0, 600),
        sourceUrl: b.url,
        cpufUrl: `${root}/bills/${b.file_number}/`,
      },
    }];
  }).sort((a, b) => b.facts.date.localeCompare(a.facts.date) || b.ref.localeCompare(a.ref));
  return new Response(JSON.stringify(items), { headers: { "content-type": "application/json" } });
};
