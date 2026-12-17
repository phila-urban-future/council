// Agenda watch, 00:15-02:15 UTC Tuesday-Saturday, i.e. weekday evenings US Eastern (watch.yml's second cron).
import { dispatch } from "../lib/dispatch.mjs"

export default async () => dispatch("watch.yml")

export const config = { schedule: "15 0-2 * * 2-6" }
