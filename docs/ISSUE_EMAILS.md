# The weekly email

One email a week, for people who follow an issue by email. Each reader sees only the issues they follow, and gets nothing in
a week without news on them. `scripts/issue_emails.py` writes it as a draft in Buttondown. A person adds the opening lines
and news links, reads it and sends it. The script can't send.

**Not running yet.** Nothing runs the script on a schedule, and the "By email" box on issue pages is hidden.

## Turning it on

1. Make a Buttondown API key that can write emails and read tags, and save it as the repository secret `BUTTONDOWN_API_KEY`.
2. Follow two issues with test addresses, create a draft, and check in Buttondown that each address sees only its own issues.
3. Add a weekly job that runs the script on Mondays, after the harvest.
4. Set the repository variable `ISSUE_EMAIL` to `1`. The next site build shows the "By email" box.

## Good to know

- See what it would write, with no key: `python scripts/issue_emails.py --preview out/`. Add `--as-of 2026-12-14` for an earlier day.
- Someone who follows an issue has the tag "Council issue: Transit". To let people drop one issue without leaving the list, mark those
  tags "subscriber editable" in Buttondown.
- A draft nobody sent rolls into the next week's. Delete the older one.
- If the record has stopped updating, the script stops with an error instead of reporting a quiet week.
