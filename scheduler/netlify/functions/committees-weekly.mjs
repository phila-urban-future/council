// Weekly committee transcripts, 12:00 UTC Saturday (committees.yml's cron).
import { dispatch } from "../lib/dispatch.mjs"

export default async () => dispatch("committees.yml")

export const config = { schedule: "0 12 * * 6" }
