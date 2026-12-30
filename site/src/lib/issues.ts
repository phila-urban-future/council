// The CPUF issues as pages people can follow (/issues/<id>/), and the link for telling CPUF a bill is in the wrong one.
import { type CpufIssue, CPUF_FLAGS, CPUF_GROUPS, cpufBillNumbers, cpufIssues, cpufTagsOf } from "./alerts";
import { type Bill, getStore } from "./data";

export interface FollowIssue { id: string; name: string; group: string }
/** Every issue and newer subject with a feed, in the order they are listed. */
export const followIssues = (): FollowIssue[] => [
  ...cpufIssues().map((i: CpufIssue) => ({ id: i.id, name: i.name, group: CPUF_GROUPS[i.group] as string })),
  ...Object.entries(CPUF_FLAGS).map(([id, name]) => ({ id, name, group: "Newer subjects" })),
];
/** Bills with an issue, newest first. */
export function billsOn(id: string): Bill[] {
  const { billsByNumber } = getStore();
  return cpufBillNumbers().filter((fn) => cpufTagsOf(fn).includes(id)).flatMap((fn) => billsByNumber.get(fn) ?? [])
    .sort((a, b) => (b.file_created ?? "").localeCompare(a.file_created ?? "") || b.file_number.localeCompare(a.file_number));
}
/** The page for flagging a bill's issues, filled in with the bill and the issues it has now. */
export const flagPath = (fn: string) => {
  const on = cpufTagsOf(fn).join(",");
  return `/flag/?bill=${encodeURIComponent(fn)}${on ? `&on=${on}` : ""}`;
};
/** The Buttondown tag for someone who follows an issue by email. Says "Council" because the Pennsylvania site has the same issues.
 *  No "&": the weekly email's template compares it. scripts/issue_emails.py uses the same name. */
export const issueTag = (name: string) => `Council issue: ${name.replaceAll("&", "and")}`;
/** The weekly email shows each person the issues they follow (scripts/issue_emails.py). Off until ISSUE_EMAIL=1 is set at build time; SIGNUP_PREVIEW=1 shows it for review. */
export const issueEmail = process.env.ISSUE_EMAIL === "1" || process.env.SIGNUP_PREVIEW === "1";
