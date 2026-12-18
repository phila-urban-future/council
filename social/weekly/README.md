# This week at City Council: weekly graphics

A 5–6 slide Instagram carousel (1080 × 1350) and a 1600 × 900 card for X, Bluesky and LinkedIn, made each week
for the coming Council session.

1. **Draft.** After each agenda watch run, `.github/workflows/social-draft.yml` checks for a Council session in the
   next week with its agenda posted. If that week has no checklist yet, it opens an issue labeled `social-week`.
   The issue suggests items for the graphics, built environment and technology first, with draft labels and
   that week's committee hearings.
2. **Review.** Check the items to feature, in order, and rewrite each label in plain words: 48 characters at most,
   60 for hearing topics. Sponsors and hearing lines can be edited too. Then add the `render` label.
3. **Render.** `.github/workflows/social-render.yml` reads the checked lines and renders the PNGs with headless
   Chrome. It saves them to the `social-drafts` branch (`weekly/<monday>/`) and shows them in a comment on the
   issue. If a label still looks like a draft, it says which one and stops. To redo the images, edit the
   checklist and add `render` again.

Nothing is posted to social media from here.

Run it locally (from the repo root):

    (cd site && node scripts/social-week.ts 2026-12-07 --issue) > body.md        # the checklist; edit it
    python scripts/social_issue.py body.md social/weekly/data
    (cd site && node scripts/social-week.ts 2026-12-07) > social/weekly/data/2026-12-07.json
    social/weekly/render.sh 2026-12-07                                          # PNGs in social/weekly/out/

Labels come from `summaries/summaries.csv` (the `short` column) once machine summaries exist; until then the
drafts are cut from bill titles and need rewriting.
