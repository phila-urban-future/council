# Zoning map changes over time

Which land changed zoning district, when, from what to what, and under which bill.

The City publishes dated full copies of its zoning map (the base-district layer). This folder
compares each copy with the next one and records every piece of land whose base district changed.
Each change is then matched to the Council bill that made it, using the City planning department's
own record of rezoning bills. It is a companion to [`bills/`](../bills) (join on the Legistar file
number) and to [`zoning_remaps/`](../zoning_remaps), which holds the weekly before-state of bills
pending since September 2026.

## Files

| Path | What it holds |
|---|---|
| `changes.csv` | One row per change area: old district, new district, acres, parcels, the bill it is matched to |
| `bills.csv` | One row per bill: change areas, acres, parcels, sponsor, Council session |
| `bills_since_2020_status.csv` | Every passed zoning-map bill since January 2020 (the last two Council terms): whether and how it shows on the City's map, acres, properties, and a plain note where it does not (not yet redrawn, not a map change, no change found) |
| `bills_2012_2019_status.csv` | The same account for every passed zoning-map bill from 22 August 2012 to 2019 (the two earlier terms) |
| `overlay_exposure.csv` | For each overlay district: rezoned lots under one acre inside it when rezoned, share of all rezoned lots, whether the homes model measures it, and net homes with and without it |
| `overlay_member_terms.csv` | Totals per prime sponsor and Council term from Build Philly Now (BPN): overlay bills, what they did to each overlay, and how many use rules got stricter or looser |
| `overlay_bills.csv` | Every passed bill since 22 Aug 2012 about an overlay district: date, sponsor, overlay named, kind (read from the title) |
| `overlay_business_exposure.csv` | Per overlay known to carry use rules: active licensed businesses inside it by type group, and commercial or industrial rezonings (acres, bills) inside it while in force. Exposure, not impact |
| `intervals.csv` | One row per pair of map copies compared: dates, change areas, acres, slivers dropped |
| `council_aggregates.csv` | For council profiles: per member, per session and per member and session: bills, acres, properties rezoned, how many went up or down in allowed capacity, and net homes allowed on lots under one acre |
| `plan2035_outcomes.csv` | Philadelphia2035 recommended zoning against today's map: acres adopted as recommended, changed to something else, or not changed, per plan |
| `plan2035_detail.csv` | The same by district: zoning before the plan, recommended, and now |
| `remap_reasons.csv` | The planning department's stated reason for each remapping it tracked: where it came from and whether it was Corrective, Advance or Mixed |
| `validation_zoning_remaps.csv` | The check against the 14 bills in `zoning_remaps/` |

The change-area shapes (`change_areas.geojson`, about 10 MB) and the City's map copies (about
60 MB each) are too big for git history. They are kept outside the repo for a release.

## How a change is measured

- **Map copies compared:** August 2012 and February 2013 (older copies, see below), March 2015, May 2016, September 2017, July 2018, December 2019,
  June 2020, December 2021, December 2022, March 2023, December 2024, December 2025, and the live
  map as re-pulled on 18 December 2026. The City names its copies by month only; the 15th is used as the date. The August 2012
  copy is dated 21 August 2012 and the February 2013 copy 8 February 2013, from their own file dates.
- **The two older copies** are not on the City's current service. The August 2012 copy (the first map under the
  reformed Code) comes from OpenDataPhilly's historic zoning maps; the February 2013 copy is the City's file as
  mirrored by PASDA and kept by the Internet Archive. Both have 29,403 polygons and the same district names as
  the later copies. Between February 2013 and March 2015 every polygon was redrawn, so that comparison relies on
  the overlay and the sliver filter; 93% of its acres match a single bill, and the City's own records agree
  (see "How it was checked").
- **Overlay, not IDs.** The City's polygon IDs do not persist between copies, so each pair is
  compared by geometry. Areas are in square feet (Pennsylvania State Plane South).
- **Slivers are dropped.** A piece under 200 square feet, or under 4 feet wide on average, is treated
  as re-drawing noise. `intervals.csv` says how many were dropped in each comparison.
- **`source`** says where a row comes from. `snapshot_diff` rows are measured change between two map
  copies. `dpd_layer` rows are the planning department's polygons for the bill, not a measured change: one
  outline per bill for 2000 to 2011, and, from August 2012 to March 2015, only for the few bills the map
  comparison did not find. See the limits below.

## How a change is matched to a bill

The planning department publishes a layer of every rezoning bill's areas, with the bill number, the
enactment date, and the district before and after (`Proposed_Zoning_Implementation_Public`). A
measured change is matched to a bill when the bill's area covers it, the bill was enacted between
the two map copies (with 45 days' grace before and 20 after), and the bill's proposed district is
the new district. `attribution` records the result:

| Value | Meaning |
|---|---|
| `matched` | Exactly one bill fits |
| `matched_joint` | Two bills cover the same land (twin bills, or the same sponsor's overlapping bills). Credited to the one covering more of it; the other is in `also_bills` |
| `matched_other_district` | The one bill enacted in the period covers the land, but the map shows a different district than the one Planning's proposal layer lists (for example 210204: Planning lists ICMX, the map shows I-2). Counted for the bill, scored on the district the map shows. For the four largest cases (210204, 210808, 241058, 250848) the enacted bill's own map exhibit was read: the City's map matches the enacted exhibit each time, so the difference is in Planning's proposal layer |
| `matched_late` / `matched_early` | The bill's district matches, but the City redrew its map after the usual lag (up to 3 years), or edited it before the bill's recorded date |
| `matched_nearby` | A leftover piece within 150 feet of one bill's matched area, in the same interval and with the same new district, and with no other candidate bill (a park or street parcel drawn with the bill's area; for example the park land in 210204). 76 pieces, 73 acres |
| `ambiguous` | More than one unrelated bill fits; all are listed in `bill`, none is credited |
| `code_mismatch` | A bill covers part of the area in the right period but proposed a different district |
| `outside_window` | A bill covers the area but was enacted outside the period |
| `unmatched` | No bill covers the area. These may be corrections to the map, not legislation |

After all matching, 1,017 pieces (224 acres) are left with no bill, against 10,500 acres matched. Six in ten of them are 0.05 acre or smaller, which look like boundary corrections rather than rezonings.
| `dpd_record` | Not measured: the planning department's own polygon for the bill, with its before and after district. Used only for bills enacted from August 2012 to March 2015 that the map comparison did not find |
| `dpd_outline` | Not measured: the planning department's outline of the bill's area, with no districts (2000 to 2011) |

Only `matched`, `dpd_record` and `dpd_outline` rows carry a `file_number`. Nothing is guessed.

## Reading it correctly

- **Annual at best.** A change is dated to the gap between two map copies, 3 to 21 months apart. The
  bill's own date is in `final_action`.
- **Land that changed twice between copies shows as one change**, and land that changed and changed
  back does not show at all.
- **No measured change before August 2012.** The 2012 code renamed every district, so earlier copies cannot be
  compared directly. Rows for 2000 to 2011 are `dpd_layer` outlines. From August 2012 on, change is measured,
  but the first two gaps are long: August 2012 to February 2013 (about 6 months) and February 2013 to March 2015
  (about 25 months), so a bill's date inside the gap is its `final_action`, not the map's.
- **`dpd_layer` rows overstate.** They are the area a bill covered, and some of that land may not
  have changed district. For bills before 2012 the layer holds one outline per bill and no
  districts; those outlines total far more land than was rezoned and should not be added to the
  measured acres.
- **The map lags the vote.** A bill that has passed may still be flagged as pending on the live map.
  It appears here once the City has redrawn the map.
- **Base districts only.** Changes to the base map are measured. Overlay districts are handled separately (see "Overlay districts"): the City keeps no dated copies of its overlay layer, so overlay changes cannot be measured from maps.
- **Parcels are today's.** `parcels` counts current Water Department parcels whose centre point falls
  in the change area. Lots have been split and merged since.
- **`session`** is the four-year Council term of the bill's final action. `planning_district` is the
  City's 18 planning districts; `council_district_2016` and `_2024` are the district lines then in force.
- **`origination`** is the planning department's label for where the remapping came from:
  `DistrictPlan` (a Philadelphia2035 district plan), `Community`, `Council`, `Applicant`, and others.

## Homes allowed (`council_aggregates.csv`): read this before using it

**Net homes allowed counts only lots under one acre (43,560 square feet).** Acres and the property counts include every lot.
`lots_1_acre_plus_excluded` says how many larger lots were left out of each row's homes figures.

- **Source of the estimates.** The homes-allowed figures were produced with Build Philly Now's BPN Property
  Intelligence platform. The platform, its rules and the property-level results are not part of this repository;
  only the aggregates in `council_aggregates.csv` are published. This is a work in progress.
- **What it is.** For each property rezoned by a bill, a zoning-capacity model of the Philadelphia Zoning Code
  estimates the homes allowed by right before and after (lot area, density, floor-area ratio, height, and the
  Code's bonuses), using the City's own district rules. A property is upzoned if that number rose, downzoned if it
  fell. It is **zoning capacity on paper, not a forecast** of homes built, and it ignores what stands on the lot.
- **Why lots under one acre.** About 960 of 116,000 rezoned lots are an acre or larger, mostly former
  industrial sites rezoned to mixed use. The model counts hundreds or thousands of homes on each, so they
  swamp everything else: with them in, the citywide net is about +51,000; without them it is about −66,000. The
  result depends on where the line is drawn (lots under 20,000 sq ft net about −109,000; under 100,000, about
  −6,000), so large sites are best reported one by one, not summed. One acre is a judgement call.
- **After the 2012 Zoning Code only.** Every bill in `council_aggregates.csv` was enacted on or after 22 August 2012,
  when the reformed Zoning Code took effect. Earlier bills appear in `bills.csv` as outlines only and are not scored
  or compared with later ones; how much the reform changed things is a separate question not addressed here.
- **Bills that undo each other.** About 1,000 properties were rezoned and later restored (for example
  8800 Tinicum Blvd in 2024 and 2025). Each bill is credited with its own gains and losses, so a member's
  added and removed homes can both be inflated by a round trip; the net is not.
- **Changed piece only.** For lots of 20,000 sq ft or more that were only partly rezoned, only the rezoned part
  is counted. Smaller split lots are counted whole.
- **Overlays.** Each property is scored with and without today's overlay districts, and the lower result is used.
  Twelve overlay districts are measured, applied only where they were in force at the time. See "Overlay districts".
- **Not scored.** Special-purpose districts count as zero homes, and some districts the model has no rule for are
  `properties_not_scored`. CMX-1 is scored from its neighbors (see "The last two Council terms"); RMX-2 is not scored: the Zoning Code sets its limits for a whole district of at least one acre rather than for each lot, so a per-lot home count would be invented. Cells with fewer than 10 property rezonings have their homes figures left blank.
- **Basis.** `measured_map_change` rows come from comparing City map copies (August 2012 onward).
  `city_planning_polygons` rows are the planning department's own polygons for the few bills (2012 to March 2015)
  the comparison did not find, which are softer. Bills before 2012 have no capacity estimate: the districts were named differently.
- **Today's lots and rules.** Lot sizes are today's, and the same current rules are applied before and after.

## The last two Council terms (2020 to today)

`bills_since_2020_status.csv` accounts for all 131 zoning-map bills passed since 6 January 2020. 122 show change on the
City's map. Two are flagged as pending on the City's live map and carry their old district until the City applies
the change (260238, and 260686, which is flagged only by a link). Six bills passed on 12 November 2026 were still
pending on 17 December and appeared on the map by 18 December. Four are not map changes (text amendments or a
"return the bill" resolution). Three have no change to find (a 4.6-acre special-purpose area the City mapped where
there was no district before, a bill that corrects measurements, and a 0.1-acre change the map already showed).
Spot-checks of nine bills against the City's live map, and seven against the streets named in the bill titles, agree.
Properties are scored on the rezoned piece of the lot where a lot is only partly rezoned (2% of rezoned lots).
**CMX-1** takes its standards from the adjacent district (the most restrictive one touching the lot), so it is scored from
the neighbors on the map copy that matches the date: a lot bounded only by other CMX-1 land counts as one home, and a lot
next to a single-family district is capped at one home. Where a lot is CMX-1 today, Build Philly Now's own CMX-1 analysis
is used. Where that analysis names a controlling district, the neighbor rule reproduces it for 92 to 95% of lots. This covers
every period from 2012; only RMX-2 rezonings (167 in all, 10 since 2020) are left unscored, on purpose (see above). CMX-1 homes are the same with and without bonuses.

**Round trips:** `round_trip_properties` counts
rezonings of properties that a later bill returned to their original district (for example 200713 and 210863), which
inflates both gross up and down counts for the members involved; the net is not affected.

## The two earlier terms (August 2012 to 2019)

`bills_2012_2019_status.csv` accounts for all 252 zoning-map bills passed between the reformed Code taking effect
(22 August 2012) and 5 January 2020: 245 show change on the City's map (2012 to 2015: 100; 2016 to 2019: 145). One has its
shape from the City planning implementation layer only (130387, 24 acres, not found by comparing map copies). One has no
change of its own: 150473 (CMX-2 to CMX-3, 0.16 acre, June 2015) shows on the map only in 2017, and that change is
credited to bill 160228-A. Five are not map changes (text amendments or "return the bill" resolutions).

## Overlay districts

Overlays add rules on top of the base district (height, density, parking, uses, review). Two files cover them.

`overlay_exposure.csv` counts, for each overlay district, the rezoned lots under one acre that sat inside it when they were rezoned. 60% of rezoned lots were inside at least one overlay then (91% on today's overlay map, because several overlays are new). The City's layer has 44 overlay symbols; the table has 48 rows because it also lists the named supplemental controls. The largest: /VDO (Fifth District, 24%), /AHC (Airport Hazard Control, 9%), /NCO (Neighborhood Conservation, 9%), /FDO (Fourth District, 8%), /TOC (7%), /CTR (Center City, 6%), /EDO (6%), /NCP (5%). The file also says, in a coarse category, whether each overlay is expected to change homes allowed, read from Title 14.

How far the homes figures can be trusted for overlays:
- **Overlays in force at the time.** An overlay is applied to a rezoning only if it existed at the start of the interval. Dates are when each bill became law (from the Code's footnotes, not Council passage): /AHP March 2022, /MIN July 2022 (its delayed effective date), /NIS September 2023, /RAN September 2024, /SEV January 2026, /UCO January 2026, /SIX March 2026. /TOC is the renamed and widened /TOD, whose transit bonus has existed since 2012, so it is not dated; its boundary is today's 1,320 ft (it was 500 ft). All other overlays are assumed to date from the 2012 Code. The City's overlay layer has no dated copies, so boundaries are today's, and later amendments to an overlay's rules are not tracked.
- **Measured.** Twelve overlays are measured in the homes figures (including /VDO, /FDO, /EDO, /MIN, /FNE, /TOC, /SIX). Scoring with them changes the homes figure for about 1 lot in 100, and the net for lots under overlays moves about 3% (-13,972 to -13,493). The overlay rules are still being reviewed with Build Philly Now, so these effects will change. Where a lot's sub-condition cannot be told from the map (for example which sub-area of an overlay it is in), the more permissive limit is used. The /MIN density table (for projects of 10 or more homes with an affordability set-aside) is not counted as by right. Where an overlay's older text is not reconstructed, no rule applies before the date the current text took effect, so earlier years may overstate homes allowed.
- **Not measured, probably no effect on homes by right.** /NCO and /UCO are review processes. /NIS bars one use. /CTR, /CDO and /ECO mostly bear on bonuses.
- **Not measured, could lower homes.** /AHC (airport height limits, 9% of rezoned lots) has no rule source yet. /WWO (Wissahickon impervious cover, 2%) and /CAO (City Avenue) are small areas. /NCP, /NCA and /NDO have not been reviewed. Homes figures for lots under these overlays are upper bounds.

### What Council did with overlays, by member and term

`overlay_member_terms.csv` has totals per member, per member and term, and per term, by prime sponsor, for overlay bills
enacted since 22 August 2012 (167 bills, 208 overlay changes). **The totals come from Build Philly Now's BPN Property
Intelligence platform**, from its reading of the bill text and Title 14. Only totals are published here; the rule-by-rule
work behind them is BPN's and is not in this repository.

How to read the numbers:
- **Overlay changes.** One bill can change several overlays, so changes outnumber bills. `created`, `expanded`, `shrunk`,
  `amended` and `repealed_or_renamed` add up to `overlay_changes`.
- **Use rules.** `use_rules_stricter` and `use_rules_looser` count changes that moved a use toward or away from
  prohibited, on the scale allowed, special exception, variance, prohibited. Where the earlier rule differed by zoning
  district, BPN compared each district. A rule stricter in some districts and looser in others is in `use_rules_both_ways`.
  Since August 2012: 122 stricter, 15 looser, 3 both ways. A rule that a bill only moved from one overlay to another is not
  counted, and neither are requirements for active ground floors. Not in any total: 45 entries where the earlier or later
  rule isn't known. Accessory uses, signs and roof decks are not covered. A few direction calls rest on how a bill's wording
  is read. This says how many rules changed, not how many properties or businesses a rule reaches.
- **Counts, not judgments.** A member's total reflects how much overlay legislation their district had, and one rule can
  matter more than ten others.
- Homes allowed are not given for overlay bills: only 27 of the 208 changes could be measured, so a total would mislead.
- `bills` can differ a little from `overlay_bills.csv`, which goes by bill titles; these totals also count bills that
  change an overlay's text without saying so in the title.

### Overlays and businesses

Overlays regulate businesses more than they regulate home counts: many ban a use, require a special exception, cap a size or require ground-floor retail. Those use rules are a separate layer from homes allowed and are being built with Build Philly Now; they are not published here, and no business results are shown per parcel.

`overlay_business_exposure.csv` counts, for the overlays known to carry use rules, the active licensed businesses inside each today (City business licenses, rentals and dumpster licenses excluded, grouped as food and drink, vehicle and parking, lodging, assembly and entertainment, vendors, child care and other) and the commercial or industrial rezonings (acres and bills) that fell inside it while it was in force.

Read it as exposure, not impact. A count says how many businesses of a kind sit inside an overlay, not how many are affected: many rules apply only in a named subarea and the counts use the whole overlay. /NIS covers most of the city and bars one use, so its 11,700 businesses are not constrained by it. Business licenses carry no medical or dental offices. Overlays are today's boundaries.

`overlay_bills.csv` lists the 148 passed bills since 22 August 2012 whose titles are about overlay districts: 22 create an overlay, 1 repeals one, 12 are map changes, and 113 amend an overlay's rules. The kind is read from the bill title and is a guide, not a legal reading. It does not measure how much an overlay bill changed what can be built; that needs the bill text and the overlay map as it stood. Council members with the most overlay bills: Squilla 35, Jones 29, Clarke 21, Gauthier 17, Johnson 13.

## Philadelphia2035 recommendations

The City publishes the recommended-zoning map as a layer for three of the 18 district plans
(River Wards, South, North) and for six later focus areas. `scripts/zoning_plan2035.py` lays each
one over the map copy from just before the plan and over the live map. Land where the plan
recommended a new district is sorted into adopted as recommended, changed to a different district,
or not changed. The other 15 district plans' recommendations exist only as PDF maps and are not
covered. For the focus areas the plan date is not in the data; July 2018 is used as "before", so a
recommendation enacted earlier reads as "no change recommended".

## Planning's reasons

`remap_reasons.csv` gathers the reason fields from the City's remapping tracking layers
(`Remappings`, `ProposedZoning_Mapboard`, `ProposedZoning_AlteredSouth01`, `PropZoning_CarrollPark`).
`plan_reason` is the department's own label: **Corrective** (zoning brought in line with what is
already there), **Advance** (zoning changed to bring about the plan), or **Mixed**. `bill_source`
says whether the bill number is the layer's own (`layer`) or was filled in because the remapping's
name matches exactly one bill in the City's rezoning-bill layer (`name_match`). About half the
remappings have no bill: many were proposed and never introduced. Built by
`scripts/zoning_remap_reasons.py`.

## How it was checked

- Against `zoning_remaps/`: the three bills whose pending flag has cleared all appear as changes and
  match the right bill. The eleven still flagged show no change, as they should.
- Against the planning department's list for August 2012 to March 2015: of its 66 enacted base-district bills
  with before and after districts, the map comparison found 60 (91%). On those bills it measured 2,508 acres
  against the department's 2,775 (90%). The six not found (87 acres) are kept as `dpd_record` rows. One
  measured bill (120214-A, 27 acres) is not on the department's list.
- Against the City's own pending flags: change areas that carried a pending-bill flag in the earlier
  copy are compared with the bill they matched (`flag_bill_before`, `flag_agrees`).

## Source and license

Zoning polygons and the rezoning-bill layer are the City of Philadelphia's, published on its ArcGIS
service. Comparison and compilation are by the Center for Philadelphia's Urban Future, under
[CC BY 4.0](../LICENSE-DATA). Credit the City of Philadelphia as the source of the underlying geometry.
Built by `scripts/zoning_history.py`.
