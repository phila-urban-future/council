// Daily pending refresh, 10:30 UTC Tuesday-Friday (pending.yml's first cron).
import { dispatch } from "../lib/dispatch.mjs"

export default async () => dispatch("pending.yml")

export const config = { schedule: "30 10 * * 2-5" }
