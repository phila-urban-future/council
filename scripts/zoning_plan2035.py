"""Philadelphia2035 recommended zoning vs what Council enacted.

For each plan whose recommended-zoning map the City publishes as a layer, overlay the
recommendation on (a) the zoning map copy from just before the plan and (b) the live map, and
sort every piece of land into: adopted as recommended, changed to something else, not changed,
or changed although the plan recommended no change. Acres, base districts only.

Usage: python scripts/zoning_plan2035.py [--data DIR]
"""
import argparse
import sys
from pathlib import Path

import geopandas as gpd
import pandas as pd
import shapely

sys.path.insert(0, str(Path(__file__).parent))
from zoning_history import CRS_FT, DATA, OUT, SNAPSHOTS, SQFT_PER_ACRE, load, norm_code  # noqa: E402

# layer file, plan name, recommended-zoning field, snapshot taken as "before the plan"
PLANS = [
    ("ProposedZoning__0", "River Wards district plan (2015)", "PropZoning", "2015-03"),
    ("ProposedZoning_AlteredSouth01__0", "South district plan (2015)", "PropZone", "2015-03"),
    ("North_ProposedZoning__0", "North district plan (2018)", "PropZone", "2016-05"),
    ("Kensington_ProposedZoning__0", "Kensington focus area", "ProposedZoning", "2018-07"),
    ("BroadandErie_ProposedZoning__0", "Broad and Erie focus area", "ProposedZoning", "2018-07"),
    ("WashingtonAve_ProposedZoning__0", "Washington Avenue focus area", "ProposedZoning", "2018-07"),
    ("NorthPhillyStation_ProposedZoning__0", "North Philadelphia Station focus area", "ProposedZoning", "2018-07"),
    ("DelawareAveFIshtown_ProposedZoning__0", "Delaware Avenue, Fishtown focus area", "ProposedZoning", "2018-07"),
    ("PropZoning_CarrollPark__0", "Carroll Park focus area", "PropZone", "2018-07"),
]
NO_REC = {"", "TBD", "NOCHANGE", "NONE", "N/A", "NA", "SAME", "EXISTING", "MULTI"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(DATA))
    data = Path(ap.parse_args().data)
    layers = {s[0]: s[1] for s in SNAPSHOTS}
    snaps = {}

    def snap(label):
        if label not in snaps:
            snaps[label] = load(data, label, layers[label])[["zcode", "geometry"]]
        return snaps[label]

    now = snap("2026-12").rename(columns={"zcode": "now"})
    ch = gpd.read_file(data / "work" / "change_areas.geojson").to_crs(CRS_FT)
    ch = ch[ch.file_number.fillna("") != ""][["file_number", "new_code", "geometry"]]
    rows, detail = [], []
    for fname, plan, field, base in PLANS:
        r = gpd.read_file(data / "aux" / f"{fname}.geojson")
        r["rec"] = r[field].map(norm_code)
        r = r[["rec", "geometry"]].to_crs(CRS_FT)
        r["geometry"] = shapely.make_valid(r.geometry.values)
        r = r[~r.geometry.is_empty]
        x = gpd.overlay(r, snap(base).rename(columns={"zcode": "before"}), how="intersection", keep_geom_type=True)
        x = gpd.overlay(x, now, how="intersection", keep_geom_type=True)
        x["sqft"] = x.area
        x = x[x.sqft >= 50]
        rec_change = ~x.rec.isin(NO_REC) & (x.rec != x.before)
        changed = x.now != x.before
        x["outcome"] = "no change recommended, none made"
        x.loc[~rec_change & changed, "outcome"] = "changed though no change was recommended"
        x.loc[rec_change & (x.now == x.rec), "outcome"] = "adopted as recommended"
        x.loc[rec_change & changed & (x.now != x.rec), "outcome"] = "changed to a different district"
        x.loc[rec_change & ~changed, "outcome"] = "recommended change not made"
        x["plan"] = plan
        # bills that touched the land where a change was recommended
        hit = gpd.sjoin(x[rec_change & changed][["outcome", "geometry"]], ch, predicate="intersects")
        bills = sorted(set(hit.file_number))
        g = (x.groupby("outcome").sqft.sum() / SQFT_PER_ACRE).round(1)
        rec_ac = float(x.loc[rec_change, "sqft"].sum() / SQFT_PER_ACRE)
        for o, a in g.items():
            rows.append({"plan": plan, "recommended_layer": fname.split("__")[0], "before_snapshot": base,
                         "outcome": o, "acres": a,
                         "share_of_recommended_change": round(a / rec_ac, 3) if rec_ac and "recommended" in o or "different" in o and rec_ac else ""})
        rows.append({"plan": plan, "recommended_layer": fname.split("__")[0], "before_snapshot": base,
                     "outcome": "bills that changed land with a recommended change", "acres": "",
                     "share_of_recommended_change": ";".join(bills)})
        d = x[rec_change].groupby(["plan", "before", "rec", "now", "outcome"]).sqft.sum().div(SQFT_PER_ACRE).round(2)
        detail.append(d.reset_index().rename(columns={"sqft": "acres"}))
        print(plan, g.to_dict(), flush=True)
    pd.DataFrame(rows).to_csv(OUT / "plan2035_outcomes.csv", index=False)
    pd.concat(detail).sort_values(["plan", "acres"], ascending=[True, False]).to_csv(OUT / "plan2035_detail.csv", index=False)


if __name__ == "__main__":
    main()
