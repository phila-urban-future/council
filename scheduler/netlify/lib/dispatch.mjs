// Ask GitHub to start one of phl-council-data's workflows now.
//
// GitHub's own `schedule:` triggers are best-effort, and for this repository
// they have been badly unreliable since the workflows moved here (Dec 2026):
// the hourly agenda watch ran 2-3 times a day, the daily refresh started 9-18
// hours late, and the Dec 14 weekly harvest never started. These Netlify
// scheduled functions call the workflow_dispatch API at the intended times.
//
// A started run behaves exactly like a scheduled one once dry_run is false:
// the workflows only change behaviour on `workflow_dispatch && inputs.dry_run`.
//
// GITHUB_DISPATCH_TOKEN: a fine-grained token limited to this one repository,
// with Actions: read and write and nothing else. It can start workflows; it
// cannot push code or read secrets.

const REPO = "phila-urban-future/phl-council-data"

export async function dispatch(workflow, inputs = {}) {
  const token = Netlify.env.get("GITHUB_DISPATCH_TOKEN")
  if (!token) throw new Error("GITHUB_DISPATCH_TOKEN is not set")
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
      body: JSON.stringify({ ref: "main", inputs: { dry_run: "false", ...inputs } }),
    },
  )
  if (res.status !== 204) {
    // Thrown so the failure shows in Netlify's function log.
    throw new Error(`dispatch ${workflow}: HTTP ${res.status} ${await res.text()}`)
  }
  console.log(`dispatched ${workflow}`)
  return new Response(null, { status: 204 })
}
