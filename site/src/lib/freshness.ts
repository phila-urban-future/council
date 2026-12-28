// How fresh the alert feeds are: the same fields at the top of each JSON feed. The times come from
// build/source_checks.json, which scripts/source_checks.py writes before a site build. Without that file (a local
// build) they are null, which readers take as unknown.
import fs from "node:fs";
import path from "node:path";
import { DATA_DIR } from "./data";

/** Days after the last good check when a reader should stop trusting silence. Most jobs rest from Friday night to
 *  Monday or Tuesday and GitHub starts them hours late, so a shorter limit would go off on ordinary weekends. */
const STALE_DAYS = 5;

export interface Freshness {
  generated_at: string;
  /** The least recent of `sources`: everything has been checked at least since then. Null if any is unknown. */
  last_successful_harvest_at: string | null;
  /** A time to compare with the clock, not a status: a status would go on saying "ok" if the site stopped building. */
  stale_after: string | null;
  sources: Record<string, string | null>;
}
const iso = (ms: number) => new Date(ms).toISOString().replace(/\.\d+Z$/, "Z");

let cache: Freshness | null = null;
export function freshness(): Freshness {
  if (cache) return cache;
  const file = path.join(DATA_DIR, "build", "source_checks.json");
  const sources: Freshness["sources"] = fs.existsSync(file) ? JSON.parse(fs.readFileSync(file, "utf8")) : {};
  const times = Object.values(sources);
  const oldest = times.length && times.every((t) => t) ? (times as string[]).sort()[0] : null;
  cache = { generated_at: iso(Date.now()), last_successful_harvest_at: oldest,
    stale_after: oldest && iso(Date.parse(oldest) + STALE_DAYS * 864e5), sources };
  return cache;
}
