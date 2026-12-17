// Agenda watch, hourly at :15 past, 11:15-23:15 UTC Monday-Friday (watch.yml's first cron).
import { dispatch } from "../lib/dispatch.mjs"

export default async () => dispatch("watch.yml")

export const config = { schedule: "15 11-23 * * 1-5" }
