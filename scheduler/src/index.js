// External scheduler for phl-council-data's workflows (a Cloudflare Worker).
//
// GitHub's own `schedule:` triggers are best-effort, and for this repository
// they have been badly unreliable since the workflows moved here (Dec 2026):
// the hourly agenda watch ran 2-3 times a day, the daily refresh started 9-18
// hours late, and the Dec 14 weekly harvest never started. This Worker wakes
// every 15 minutes (one cron trigger, see wrangler.toml) and starts whichever
// workflows are due, through GitHub's workflow_dispatch API.
//
// A started run behaves exactly like a scheduled one once dry_run is false:
// the workflows only change behaviour on `workflow_dispatch && inputs.dry_run`.
//
// GITHUB_DISPATCH_TOKEN (a Worker secret): a fine-grained token limited to
// this one repository, with Actions: read and write and nothing else. It can
// start workflows; it cannot push code or read secrets.

const REPO = "phila-urban-future/phl-council-data"

// Same times as each workflow's own cron lines, in UTC.
// days: 0 = Sunday ... 6 = Saturday.
export const SCHEDULE = [
  // Agenda watch: hourly at :15, 11:15-23:15 Mon-Fri, and 00:15-02:15 Tue-Sat
  // (weekday evenings US Eastern).
  { workflow: "watch.yml", minute: 15, hours: range(11, 23), days: [1, 2, 3, 4, 5] },
  { workflow: "watch.yml", minute: 15, hours: range(0, 2), days: [2, 3, 4, 5, 6] },
  // Daily pending refresh: 10:30 Tue-Fri, and 01:30 Fri (Thursday evening US Eastern).
  { workflow: "pending.yml", minute: 30, hours: [10], days: [2, 3, 4, 5] },
  { workflow: "pending.yml", minute: 30, hours: [1], days: [5] },
  // Weekly Legistar harvest: 09:00 Monday. Runs about two hours.
  { workflow: "harvest.yml", minute: 0, hours: [9], days: [1] },
  // Weekly committee transcripts: 12:00 Saturday.
  { workflow: "committees.yml", minute: 0, hours: [12], days: [6] },
]

function range(a, b) {
  return Array.from({ length: b - a + 1 }, (_, i) => a + i)
}

// The workflows due at this tick. The cron fires at :00, :15, :30 and :45;
// minutes are compared after rounding down to the quarter hour, so a tick
// that arrives a little late still matches.
export function due(date) {
  const minute = Math.floor(date.getUTCMinutes() / 15) * 15
  const hour = date.getUTCHours()
  const day = date.getUTCDay()
  return SCHEDULE.filter(
    (s) => s.minute === minute && s.hours.includes(hour) && s.days.includes(day),
  ).map((s) => s.workflow)
}

async function dispatch(workflow, token) {
  const res = await fetch(
    `https://api.github.com/repos/${REPO}/actions/workflows/${workflow}/dispatches`,
    {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        Accept: "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "cpuf-scheduler",
      },
      body: JSON.stringify({ ref: "main", inputs: { dry_run: "false" } }),
    },
  )
  if (res.status !== 204) {
    throw new Error(`dispatch ${workflow}: HTTP ${res.status} ${await res.text()}`)
  }
  console.log(`dispatched ${workflow}`)
}

export default {
  async scheduled(event, env) {
    const workflows = due(new Date(event.scheduledTime))
    if (!workflows.length) return
    if (!env.GITHUB_DISPATCH_TOKEN) throw new Error("GITHUB_DISPATCH_TOKEN is not set")
    // Thrown errors show in the Worker's logs and Cron Events.
    const results = await Promise.allSettled(
      workflows.map((w) => dispatch(w, env.GITHUB_DISPATCH_TOKEN)),
    )
    const failed = results.filter((r) => r.status === "rejected")
    if (failed.length) throw new Error(failed.map((r) => r.reason.message).join("; "))
  },
}
