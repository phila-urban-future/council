// Daily pending refresh, 01:30 UTC Friday = Thursday evening US Eastern, after Thursday's session (pending.yml's second cron).
import { dispatch } from "../lib/dispatch.mjs"

export default async () => dispatch("pending.yml")

export const config = { schedule: "30 1 * * 5" }
