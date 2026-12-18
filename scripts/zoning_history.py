"""Historical zoning-map changes from the City's dated base-district snapshots.

The City keeps dated full copies of its zoning base-district layer on its ArcGIS org
(Zoning_BaseDistricts_032015 ... _122025, plus the live layer). They are too big for git
(~60 MB each), so they are mirrored outside the repo (`--data`, default
/Volumes/Elements/philly-platform/_zoning_history) and attached to a release.

  diff      overlay consecutive snapshots: every piece of land whose base district changed
  attribute match each change area to the passed zoning_map bill that made it
  parcels   count today's PWD parcels whose centroid falls in each change area
  check     sanity checks on the committed tables

Only the small derived tables are committed, in zoning_history/.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import tomllib
from datetime import date
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "zoning_history"
DATA = Path("/Volumes/Elements/philly-platform/_zoning_history")
CRS_FT = 2272  # NAD83 / Pennsylvania South (ftUS)
SQFT_PER_ACRE = 43560.0

# (label, layer, nominal date). The City names copies by month only; we take the 15th.
SNAPSHOTS = [
    ("2012-08", "Zoning_PreAug2012", date(2012, 8, 15)),
    ("2015-03", "Zoning_BaseDistricts_032015", date(2015, 3, 15)),
    ("2016-05", "Zoning_BaseDistricts_052016", date(2016, 5, 15)),
    ("2017-09", "zoning_basedistricts_092017", date(2017, 9, 15)),
    ("2018-07", "zoning_basedistricts_072018", date(2018, 7, 15)),
    ("2019-12", "zoning_basedistricts_122019", date(2019, 12, 15)),
    ("2020-06", "zoning_basedistricts_062020", date(2020, 6, 15)),
    ("2021-12", "zoning_basedistricts_122021", date(2021, 12, 15)),
    ("2022-12", "zoning_basedistricts_122022", date(2022, 12, 15)),
    ("2023-03", "zoning_basedistricts_032023", date(2023, 3, 15)),
    ("2024-12", "zoning_basedistricts_122024", date(2024, 12, 15)),
    ("2025-12", "zoning_basedistricts_122025", date(2025, 12, 15)),
    ("2026-12", "Zoning_BaseDistricts", None),  # live layer; date = day it was fetched
]

# Slivers from re-digitising are not rezonings. A piece is kept only if it is at least
# MIN_AREA square feet and on average at least MIN_WIDTH feet wide (2 * area / perimeter).
MIN_AREA = 200.0
MIN_WIDTH = 4.0


def snapshot_path(data: Path, label: str, layer: str) -> Path:
    hits = sorted((data / "snapshots").glob(f"*__{layer}.geojson"))
    if not hits:
        sys.exit(f"missing snapshot {layer} in {data}/snapshots; run fetch.py first")
    return hits[0]


def norm_code(code: str | None) -> str:
    c = (code or "").strip().upper().replace(" ", "")
    return c


def load(data: Path, label: str, layer: str) -> gpd.GeoDataFrame:
    p = snapshot_path(data, label, layer)
    g = gpd.read_file(p)
    g.columns = [c.lower() for c in g.columns]
    code_col = "long_code" if "long_code" in g.columns else "code"
    g["zcode"] = g[code_col].map(norm_code)
    g["pending_bill"] = g["pendingbill"] if "pendingbill" in g.columns else None
    g = g[["zcode", "pending_bill", "geometry"]].to_crs(CRS_FT)
    g["geometry"] = shapely.make_valid(g.geometry.values)
    g = g[~g.geometry.is_empty]
    return g


def fetched_date(data: Path, layer: str) -> date:
    p = snapshot_path(data, "", layer)
    with open(p) as f:
        head = f.read(400)
    m = re.search(r'"fetched": "(\d{4}-\d{2}-\d{2})"', head)
    return date.fromisoformat(m.group(1)) if m else date.today()


def key(gdf: gpd.GeoDataFrame) -> pd.Series:
    """Cheap fingerprint of a polygon and its district: area, bounds, vertex count."""
    g = gdf.geometry.values
    b = np.round(shapely.bounds(g), 1)
    parts = [gdf.zcode.values, np.round(shapely.area(g), 0).astype(np.int64).astype(str),
             shapely.get_num_coordinates(g).astype(str)] + [b[:, i].astype(str) for i in range(4)]
    return pd.Series(["|".join(t) for t in zip(*parts)], index=gdf.index)


def diff_pair(a: gpd.GeoDataFrame, b: gpd.GeoDataFrame) -> tuple[gpd.GeoDataFrame, dict]:
    """Pieces of land whose base district differs between a and b."""
    ka = key(a)
    kb = set(key(b))
    a2 = a[~ka.isin(kb)]
    # B polygons that touch the unmatched A area
    idx = b.sindex.query(a2.geometry.values, predicate="intersects")
    b2 = b.iloc[np.unique(idx[1])]
    pieces = gpd.overlay(a2.rename(columns={"zcode": "old_code", "pending_bill": "pending_bill_before"}),
                         b2.rename(columns={"zcode": "new_code"}).drop(columns="pending_bill"),
                         how="intersection", keep_geom_type=True)
    pieces = pieces[pieces.old_code != pieces.new_code].copy()
    pieces["area"] = pieces.area
    pieces["width"] = 2 * pieces.area / pieces.length.replace(0, np.nan)
    keep = (pieces.area >= MIN_AREA) & (pieces.width >= MIN_WIDTH)
    stats = {"unmatched_polys_before": int(len(a2)), "pieces": int(len(pieces)),
             "slivers_dropped": int((~keep).sum()),
             "sliver_sqft_dropped": round(float(pieces.loc[~keep, "area"].sum()), 1)}
    pieces = pieces[keep]
    # Merge touching pieces with the same old -> new change into one change area.
    rows = []
    for (oc, nc), grp in pieces.groupby(["old_code", "new_code"]):
        merged = shapely.union_all(shapely.buffer(grp.geometry.values, 0.05))
        parts = getattr(merged, "geoms", [merged])
        for part in parts:
            sel = grp[grp.intersects(part)]
            bills = sorted({x for x in sel.pending_bill_before.dropna() if x not in ("N/A", "", None)})
            rows.append({"old_code": oc, "new_code": nc, "pending_bill_before": ";".join(bills),
                         "geometry": part.buffer(-0.05)})
    out = gpd.GeoDataFrame(rows, geometry="geometry", crs=CRS_FT)
    if len(out):
        out["area_sqft"] = out.area.round(1)
    return out, stats


def cmd_diff(args):
    data = Path(args.data)
    OUT.mkdir(exist_ok=True)
    pairs = list(zip(SNAPSHOTS, SNAPSHOTS[1:]))
    if args.only:
        pairs = [p for p in pairs if p[1][0] in args.only]
    allg, stats = [], []
    prev = None
    for (la, layer_a, da), (lb, layer_b, db) in pairs:
        a = prev if prev is not None and prev[0] == la else (la, load(data, la, layer_a))
        b = (lb, load(data, lb, layer_b))
        db = db or fetched_date(data, layer_b)
        print(f"{la} -> {lb}: {len(a[1])} / {len(b[1])} polygons", flush=True)
        g, st = diff_pair(a[1], b[1])
        g.insert(0, "interval", f"{la}..{lb}")
        g.insert(1, "date_before", da.isoformat())
        g.insert(2, "date_after", db.isoformat())
        allg.append(g)
        stats.append({"interval": f"{la}..{lb}", "date_before": da.isoformat(), "date_after": db.isoformat(),
                      "change_areas": len(g), "acres": round(float(g.area_sqft.sum()) / SQFT_PER_ACRE, 2) if len(g) else 0,
                      **st})
        print("  ", stats[-1], flush=True)
        prev = b
    g = pd.concat(allg, ignore_index=True)
    g = gpd.GeoDataFrame(g, geometry="geometry", crs=CRS_FT)
    g["change_id"] = [f"{iv.replace('..', '_')}-{i:04d}" for i, iv in
                      zip(g.groupby("interval").cumcount() + 1, g.interval)]
    c = g.geometry.representative_point().to_crs(4326)
    g["lon"], g["lat"] = c.x.round(6), c.y.round(6)
    g.to_crs(4326).to_file(data / "work" / "change_areas_raw.geojson" if (data / "work").exists()
                            else _mk(data / "work") / "change_areas_raw.geojson", driver="GeoJSON")
    pd.DataFrame(stats).to_csv(data / "work" / "diff_stats.csv", index=False)
    print("wrote", len(g), "change areas")


def _mk(p: Path) -> Path:
    p.mkdir(parents=True, exist_ok=True)
    return p


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(DATA))
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("diff")
    d.add_argument("--only", nargs="*", help="labels of the 'after' snapshots to diff")
    a = ap.parse_args()
    {"diff": cmd_diff}[a.cmd](a)
