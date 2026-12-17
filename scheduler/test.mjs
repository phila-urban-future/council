// node scheduler/test.mjs : checks the schedule table against each workflow's cron.
import assert from "node:assert/strict"
import { due } from "./src/index.js"
const at = (iso) => due(new Date(iso))
// 2026-12-21 is a Monday.
assert.deepEqual(at("2026-12-21T09:00:00Z"), ["harvest.yml"])
assert.deepEqual(at("2026-12-21T09:02:00Z"), ["harvest.yml"])   // a late tick still counts
assert.deepEqual(at("2026-12-21T10:30:00Z"), [])                // no Monday refresh
assert.deepEqual(at("2026-12-22T10:30:00Z"), ["pending.yml"])   // Tuesday
assert.deepEqual(at("2026-12-25T01:30:00Z"), ["pending.yml"])   // Friday 01:30
assert.deepEqual(at("2026-12-24T01:30:00Z"), [])                // Thursday 01:30: no
assert.deepEqual(at("2026-12-21T11:15:00Z"), ["watch.yml"])
assert.deepEqual(at("2026-12-21T23:15:00Z"), ["watch.yml"])
assert.deepEqual(at("2026-12-21T00:15:00Z"), [])                // Monday 00:15: no
assert.deepEqual(at("2026-12-26T02:15:00Z"), ["watch.yml"])     // Saturday 02:15
assert.deepEqual(at("2026-12-26T12:00:00Z"), ["committees.yml"])
assert.deepEqual(at("2026-12-27T11:15:00Z"), [])                // Sunday
let n = 0
for (let t = Date.parse("2026-12-21T00:00:00Z"); t < Date.parse("2026-12-28T00:00:00Z"); t += 15 * 60e3)
  n += at(new Date(t).toISOString()).filter((w) => w === "watch.yml").length
assert.equal(n, 13 * 5 + 3 * 5)                                 // 80 watch runs a week, as the crons say
console.log("schedule ok")
