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
import shutil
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
    ("2012-08", "zoning-base-philadelphia-2012-08", date(2012, 8, 21)),  # OpenDataPhilly historic maps; file dated 21 Aug 2012
    ("2013-02", "PhiladelphiaZoning_BaseDistricts201302", date(2013, 2, 8)),  # PASDA copy via the Internet Archive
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
    if not isinstance(code, str):
        return ""
    c = code.strip().upper().replace(" ", "")
    # DPD sometimes drops the hyphen: CMX3 -> CMX-3, I2 -> I-2, RSA5 -> RSA-5, CMX2.5 -> CMX-2.5
    m = re.fullmatch(r"(RSD|RSA|RTA|RM|RMX|CMX|CA|IRMX|I|SP)(\d[\d.]*)", c)
    return f"{m.group(1)}-{m.group(2)}" if m else c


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


# ─── attribution ──────────────────────────────────────────────────────────────

# Council terms: a session is named by its first year.
def session_of(d: date | None) -> str:
    if d is None:
        return ""
    start = 2000 + 4 * ((d.year - 2000) // 4)
    # A term starts on the first Monday of January; a bill finally passed in early
    # January still belongs to the outgoing Council only if before the swearing-in.
    if d.month == 1 and d.day <= 5 and d.year == start:
        start -= 4
    return f"{start}-{start + 3}"


def bill_key(s) -> str:
    return str(s or "").strip().upper()


def load_dpd(data: Path) -> gpd.GeoDataFrame:
    p = data / "aux" / "ProposedZoning_Implementation_Public_View__0.geojson"
    g = gpd.read_file(p)
    g.columns = [c.lower() for c in g.columns]
    g["bill"] = g["bill_number_txt"].map(bill_key)
    g["enacted"] = pd.to_datetime(g["enacted_date"].astype(object), format="%m/%d/%Y", errors="coerce")
    g["prop"] = g["propzone"].map(norm_code)
    g["exist"] = g["existcode"].map(norm_code)
    g = g[~g.geometry.is_empty & g.geometry.notna()].to_crs(CRS_FT)
    g["geometry"] = shapely.make_valid(g.geometry.values)
    return g


def load_bills() -> pd.DataFrame:
    leg = pd.read_csv(ROOT / "data" / "processed" / "legislation.csv", dtype=str)
    z = leg.copy()
    z["bill"] = z.file_number.map(bill_key)
    z["final"] = pd.to_datetime(z.final_action, errors="coerce")
    return z[["bill", "file_number", "work_kind", "status", "outcome", "final", "prime_sponsor", "title"]]


def resolve(bill: str, index) -> str:
    """DPD writes the City's number; the record may be the re-issue (-A, -B) or vice versa."""
    if bill in index:
        return bill
    for suf in ("-A", "-B", "-C"):
        if bill + suf in index:
            return bill + suf
    base = re.sub(r"-[A-Z]$", "", bill)
    return base if base in index else ""


# How far outside the snapshot window an enactment may fall and still be credited: the
# City names copies by month only, and the map is edited some days after signing.
WINDOW_BEFORE = pd.Timedelta(days=45)
WINDOW_AFTER = pd.Timedelta(days=20)


def cmd_attribute(args):
    data = Path(args.data)
    work = data / "work"
    ch = gpd.read_file(work / "change_areas_raw.geojson").to_crs(CRS_FT)
    ch = ch[ch.area_sqft >= MIN_AREA].reset_index(drop=True)
    dpd = load_dpd(data)
    bills = load_bills().set_index("bill")
    idx = dpd.sindex.query(ch.geometry.values, predicate="intersects")
    cand = pd.DataFrame({"ci": idx[0], "di": idx[1]})
    inter = shapely.intersection(ch.geometry.values[cand.ci], dpd.geometry.values[cand.di])
    cand["ov"] = shapely.area(inter)
    cand["share"] = cand.ov / ch.area_sqft.values[cand.ci]
    cand = cand[(cand.share >= 0.3) | (cand.ov >= 5000)]
    cand["bill"] = dpd.bill.values[cand.di]
    cand["enacted"] = dpd.enacted.values[cand.di]
    cand["prop"] = dpd.prop.values[cand.di]
    cand["origination"] = dpd.origination.values[cand.di]
    cand["remap_name"] = dpd.remapping_name.values[cand.di]
    db = pd.to_datetime(ch.date_before.values[cand.ci])
    da = pd.to_datetime(ch.date_after.values[cand.ci])
    cand["in_window"] = (cand.enacted >= db - WINDOW_BEFORE) & (cand.enacted <= da + WINDOW_AFTER)
    # "MULTI" = the bill's polygon covers several proposed districts; the code can't be checked
    cand["code_ok"] = (cand.prop.values == ch.new_code.values[cand.ci]) | (cand.prop.values == "MULTI")
    out = []
    for ci, row in ch.iterrows():
        c = cand[cand.ci == ci]
        good = c[c.in_window & c.code_ok]
        win = c[c.in_window]
        flagged = [b for b in str(row.pending_bill_before or "").split(";") if b]
        also = ""
        area = float(row.area_sqft)

        def covers(frame):  # share of this change area lying inside each candidate bill's polygons
            return frame.groupby("bill").ov.sum() / area

        if good.bill.nunique() == 1:
            status, bill = "matched", good.bill.iloc[0]
        elif good.bill.nunique() > 1:
            g2 = good.groupby("bill").ov.sum().sort_values(ascending=False)
            if (g2 / area >= 0.6).all():
                # twin bills drawn over the same land: credited to the larger, the other named in also_bills
                status, bill, also = "matched_joint", g2.index[0], ";".join(g2.index[1:])
            elif len({bills.prime_sponsor.get(resolve(x, bills.index), x) for x in g2.index}) == 1:
                # different bills, same sponsor: the member's total is right either way; credited to the larger overlap
                status, bill, also = "matched_joint", g2.index[0], ";".join(g2.index[1:])
            else:
                status, bill = "ambiguous", ";".join(g2.index)
        elif win.bill.nunique() == 1 and covers(win).iloc[0] >= 0.8:
            # the one bill enacted in this window covers the land, but the map shows a different district
            status, bill = "matched_other_district", win.bill.iloc[0]
        elif win.bill.nunique() >= 1:
            status, bill = "code_mismatch", ";".join(sorted(win.bill.unique()))
        elif len(c):
            status, bill = "outside_window", ";".join(sorted(c.bill.unique()))
            ok = c[c.code_ok]
            if ok.bill.nunique() == 1 and covers(ok).iloc[0] >= 0.8:
                en, b0, a0 = ok.enacted.iloc[0], pd.Timestamp(row.date_before), pd.Timestamp(row.date_after)
                if b0 - pd.Timedelta(days=3 * 365) <= en < b0 - WINDOW_BEFORE:
                    status, bill = "matched_late", ok.bill.iloc[0]  # City redrew its map after the usual lag
                elif a0 + WINDOW_AFTER < en <= a0 + pd.Timedelta(days=365):
                    status, bill = "matched_early", ok.bill.iloc[0]  # map edited before the bill's recorded date
        else:
            status, bill = "unmatched", ""
        top = (good if len(good) else c).sort_values("ov", ascending=False)
        out.append({"change_id": row.change_id, "attribution": status, "bill": bill,
                    "origination": top.origination.iloc[0] if len(top) else "",
                    "remap_name": top.remap_name.iloc[0] if len(top) else "",
                    "flag_bill_before": ";".join(flagged),
                    "also_bills": also,
                    "flag_agrees": (bill in flagged) if flagged and status == "matched" else ""})
    att = pd.DataFrame(out)
    # Nearby pass: a leftover piece within NEARBY_FT of one bill's matched area, in the same interval and with the same
    # new district, and with no other candidate bill, belongs to that bill (a park or street parcel drawn with it).
    g2 = ch[["change_id", "interval", "new_code", "geometry"]].merge(att[["change_id", "attribution", "bill"]], on="change_id")
    g2 = g2.set_geometry("geometry").to_crs(CRS_FT)
    left = g2[g2.attribution.isin(["outside_window", "unmatched"])]
    base = g2[(g2.attribution == "matched") & (g2.bill != "")]
    if len(left) and len(base):
        sj = gpd.sjoin(left.assign(geometry=left.buffer(NEARBY_FT))[["change_id", "interval", "new_code", "geometry"]],
                       base[["bill", "interval", "new_code", "geometry"]], predicate="intersects", lsuffix="l", rsuffix="b")
        sj = sj[(sj.interval_l == sj.interval_b) & (sj.new_code_l == sj.new_code_b)]
        one = sj.groupby("change_id").bill.agg(lambda x: x.unique().tolist())
        one = one[one.map(len) == 1]
        for cid, bl in one.items():
            att.loc[att.change_id == cid, ["attribution", "bill"]] = ["matched_nearby", bl[0]]
    res = ch.drop(columns="geometry").merge(att, on="change_id")
    res["file_number"] = [resolve(b, bills.index) if s.startswith("matched") else "" for b, s in zip(res.bill, res.attribution)]
    res["work_kind"] = res.file_number.map(lambda f: bills.work_kind.get(f, "") if f else "")
    res.to_csv(work / "attribution.csv", index=False)
    s = res.groupby("attribution").agg(n=("change_id", "size"), acres=("area_sqft", lambda x: x.sum() / SQFT_PER_ACRE))
    print(s.round(1))
    m = res[res.attribution.str.startswith("matched")]
    print("matched bills with no record:", sorted(set(m.loc[m.file_number == "", "bill"])))
    print("work_kind of matched acres:", (m.groupby("work_kind").area_sqft.sum() / SQFT_PER_ACRE).round(1).to_dict())


# ─── parcels, districts, committed tables ─────────────────────────────────────

NEARBY_FT = 150
FIRST_NEW_CODE = pd.Timestamp("2012-08-22")  # the reformed Zoning Code took effect


def load_parcels(data: Path) -> gpd.GeoDataFrame:
    with open(data / "parcels" / "pwd_parcels_centroids.json") as f:
        d = json.load(f)
    p = pd.DataFrame(d["rows"], columns=d["columns"]).dropna(subset=["lon", "lat"])
    # Lot area: the water department's gross area, else the polygon area (Web Mercator m2 -> true sq ft)
    merc = p.shape_area_m2_mercator * np.cos(np.radians(p.lat)) ** 2 * 10.7639
    p["lot_sqft"] = np.where(p.gross_area.fillna(0) > 0, p.gross_area, merc).round(0)
    return gpd.GeoDataFrame(p[["parcelid", "brt_id", "address", "lot_sqft"]],
                            geometry=gpd.points_from_xy(p.lon, p.lat), crs=4326).to_crs(CRS_FT)


def tag_districts(data: Path, pts: gpd.GeoSeries) -> pd.DataFrame:
    out = pd.DataFrame(index=pts.index)
    for col, layer, field in [("planning_district", "Planning_Districts__0", "dist_name"),
                              ("council_district_2016", "Council_Districts_2016__0", "DISTRICT"),
                              ("council_district_2024", "Council_Districts_2024__0", "district")]:
        z = gpd.read_file(data / "aux" / f"{layer}.geojson").to_crs(CRS_FT)
        j = gpd.sjoin(gpd.GeoDataFrame(geometry=pts), z[[field, "geometry"]], how="left", predicate="within")
        out[col] = j[~j.index.duplicated()][field].astype(str).replace("nan", "")
    return out


def cmd_build(args):
    data = Path(args.data)
    work = data / "work"
    OUT.mkdir(exist_ok=True)
    ch = gpd.read_file(work / "change_areas_raw.geojson").to_crs(CRS_FT)
    att = pd.read_csv(work / "attribution.csv", dtype=str)
    ch = ch.merge(att[["change_id", "attribution", "bill", "file_number", "work_kind", "origination",
                       "remap_name", "also_bills", "flag_bill_before", "flag_agrees"]], on="change_id")
    ch["source"] = "snapshot_diff"

    # Bills enacted before the first new-code copy: DPD's own polygons, not measured change.
    dpd = load_dpd(data)
    bills = load_bills().set_index("bill")
    # Before the 2012 code: DPD's outline per bill (not measured). From Aug 2012 to Mar 2015 the maps are compared
    # directly; DPD's own polygons are kept only for bills the comparison did not find (flagged dpd_record).
    early = dpd[(dpd.remap_status == "Enacted") & (dpd.enacted >= "2000-01-01") & (dpd.enacted < "2015-03-16")
                & dpd.type_.str.contains("Base", na=False)].copy()
    early["file_number"] = early.bill.map(lambda b: resolve(b, bills.index))
    measured = set(ch.loc[ch.attribution.str.startswith("matched"), "file_number"])
    early = early[(early.enacted < FIRST_NEW_CODE) | ~early.file_number.isin(measured)]
    pre = early.exist == "PRE2012"  # before the 2012 code DPD records only the bill's outline
    early = early[pre | (early.exist != early.prop)]
    pre = early.exist == "PRE2012"
    early = early.rename(columns={"exist": "old_code", "prop": "new_code"})
    early.loc[pre, ["old_code", "new_code"]] = ""
    early["work_kind"] = early.file_number.map(lambda f: bills.work_kind.get(f, "") if f else "")
    early["interval"] = "dpd_pre2015"
    early["date_before"] = ""
    early["date_after"] = early.enacted.dt.date.astype(str)
    early["attribution"] = np.where(pre, "dpd_outline", "dpd_record")
    early["source"] = "dpd_layer"
    early["area_sqft"] = early.area.round(1)
    early["change_id"] = [f"dpd-{b}-{i:03d}" for i, b in zip(early.groupby("bill").cumcount() + 1, early.bill)]
    for c in ["pending_bill_before", "flag_bill_before", "flag_agrees", "also_bills"]:
        early[c] = ""
    early = early[["interval", "date_before", "date_after", "old_code", "new_code", "pending_bill_before",
                   "area_sqft", "change_id", "attribution", "bill", "file_number", "work_kind", "origination",
                   "remapping_name", "flag_bill_before", "flag_agrees", "source", "geometry"]]
    early = early.rename(columns={"remapping_name": "remap_name"})
    allc = pd.concat([ch.drop(columns=["lon", "lat"], errors="ignore"), early], ignore_index=True)
    allc = gpd.GeoDataFrame(allc, geometry="geometry", crs=CRS_FT)
    rp = allc.geometry.representative_point()
    allc = allc.join(tag_districts(data, rp))
    c4 = rp.to_crs(4326)
    allc["lon"], allc["lat"] = c4.x.round(6), c4.y.round(6)

    # Parcels: today's PWD parcels whose centroid is inside a change area.
    par = load_parcels(data)
    j = gpd.sjoin(par, allc[["change_id", "geometry"]], how="inner", predicate="within")
    pc = j.groupby("change_id").agg(parcels=("parcelid", "size"), parcel_lot_sqft=("lot_sqft", "sum"))
    allc = allc.merge(pc, left_on="change_id", right_index=True, how="left")
    allc["parcels"] = allc.parcels.fillna(0).astype(int)
    pj = j.drop(columns=["geometry", "index_right"]).merge(
        allc[["change_id", "old_code", "new_code", "file_number", "attribution", "interval", "source"]], on="change_id")
    pj.to_csv(work / "parcel_changes.csv", index=False)  # local only: input to the capacity scoring

    # Bill metadata and Council session
    allc["final_action"] = allc.file_number.map(lambda f: bills.final.get(f) if f else None)
    allc["prime_sponsor"] = allc.file_number.map(lambda f: bills.prime_sponsor.get(f, "") if f else "")
    allc["session"] = allc.final_action.map(lambda d: session_of(d.date()) if pd.notna(d) else "")
    allc["acres"] = (allc.area_sqft / SQFT_PER_ACRE).round(3)

    cols = ["change_id", "source", "interval", "date_before", "date_after", "old_code", "new_code", "acres",
            "area_sqft", "parcels", "attribution", "file_number", "bill", "work_kind", "session", "prime_sponsor",
            "origination", "remap_name", "also_bills", "flag_bill_before", "flag_agrees", "planning_district",
            "council_district_2016", "council_district_2024", "lon", "lat"]
    t = allc[cols].copy()
    t["final_action"] = allc.final_action.dt.date.astype(str).replace("NaT", "")
    t.sort_values(["source", "interval", "change_id"]).to_csv(OUT / "changes.csv", index=False)

    g = allc[["change_id", "old_code", "new_code", "file_number", "attribution", "geometry"]].to_crs(4326)
    g["geometry"] = shapely.set_precision(g.geometry.values, 1e-6)
    g.to_file(OUT / "change_areas.geojson", driver="GeoJSON", COORDINATE_PRECISION=6)

    m = t[t.file_number.fillna("") != ""]
    b = m.groupby("file_number").agg(
        final_action=("final_action", "first"), session=("session", "first"), prime_sponsor=("prime_sponsor", "first"),
        work_kind=("work_kind", "first"), source=("source", "first"), origination=("origination", "first"),
        remap_name=("remap_name", "first"), change_areas=("change_id", "size"), acres=("acres", "sum"),
        parcels=("parcels", "sum"), intervals=("interval", lambda x: ";".join(sorted(set(x)))),
        planning_districts=("planning_district", lambda x: ";".join(sorted(set(x) - {""}))))
    b["acres"] = b.acres.round(2)
    b.sort_values("final_action").to_csv(OUT / "bills.csv")
    shutil.copy(work / "diff_stats.csv", OUT / "intervals.csv")
    if (work / "validation_zoning_remaps.csv").exists():
        shutil.copy(work / "validation_zoning_remaps.csv", OUT / "validation_zoning_remaps.csv")
    print(t.groupby(["source", "attribution"]).agg(n=("change_id", "size"), acres=("acres", "sum"),
                                                   parcels=("parcels", "sum")).round(1))
    print("bills:", len(b))


def _mk(p: Path) -> Path:
    p.mkdir(parents=True, exist_ok=True)
    return p


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(DATA))
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("diff")
    d.add_argument("--only", nargs="*", help="labels of the 'after' snapshots to diff")
    sub.add_parser("attribute")
    sub.add_parser("build")
    a = ap.parse_args()
    {"diff": cmd_diff, "attribute": cmd_attribute, "build": cmd_build}[a.cmd](a)
