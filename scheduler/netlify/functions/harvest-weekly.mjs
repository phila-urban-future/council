// Weekly Legistar harvest, 09:00 UTC Monday (harvest.yml's cron). Runs about two hours.
import { dispatch } from "../lib/dispatch.mjs"

export default async () => dispatch("harvest.yml")

export const config = { schedule: "0 9 * * 1" }
