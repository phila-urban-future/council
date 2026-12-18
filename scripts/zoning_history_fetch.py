"""Mirror the City's dated zoning base-district snapshots and PWD parcel centroids.

Polite: one request per second, CPUF user agent. Resumable: a finished layer is skipped.
Usage: python fetch.py <outdir>
"""
import json
import sys
import time
from pathlib import Path

import requests

UA = "Mozilla/5.0 (compatible; CPUF-civic-record/1.0)"
BASE = "https://services.arcgis.com/fLeGjb7u4uXqeF9q/arcgis/rest/services"
LAYERS = [
    ("2012-08-pre", "Zoning_PreAug2012"),
    ("2015-03", "Zoning_BaseDistricts_032015"),
    ("2016-05", "Zoning_BaseDistricts_052016"),
    ("2017-09", "zoning_basedistricts_092017"),
    ("2018-07", "zoning_basedistricts_072018"),
    ("2019-12", "zoning_basedistricts_122019"),
    ("2020-06", "zoning_basedistricts_062020"),
    ("2021-12", "zoning_basedistricts_122021"),
    ("2022-12", "zoning_basedistricts_122022"),
    ("2023-03", "zoning_basedistricts_032023"),
    ("2024-12", "zoning_basedistricts_122024"),
    ("2025-12", "zoning_basedistricts_122025"),
    ("current", "Zoning_BaseDistricts"),
]
S = requests.Session()
S.headers["User-Agent"] = UA


def get(url, params):
    for attempt in range(5):
        time.sleep(1.0)
        try:
            r = S.get(url, params=params, timeout=120)
            r.raise_for_status()
            d = r.json()
            if "error" in d:
                raise RuntimeError(d["error"])
            return d
        except Exception as e:  # noqa: BLE001
            print("  retry", attempt, e, flush=True)
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"failed {url} {params}")


def mirror_layer(label, name, out):
    dest = out / "snapshots" / f"{label}__{name}.geojson"
    if dest.exists():
        print("skip", dest.name)
        return
    url = f"{BASE}/{name}/FeatureServer/0/query"
    meta = get(f"{BASE}/{name}/FeatureServer/0", {"f": "json"})
    oid = meta.get("objectIdField") or "objectid"
    count = get(url, {"where": "1=1", "returnCountOnly": "true", "f": "json"})["count"]
    feats, off = [], 0
    while off < count:
        d = get(url, {"where": "1=1", "outFields": "*", "outSR": 4326, "f": "geojson",
                      "orderByFields": oid, "resultOffset": off, "resultRecordCount": 2000})
        feats += d["features"]
        off += 2000
        print(f"  {name} {len(feats)}/{count}", flush=True)
    if len(feats) != count:
        raise RuntimeError(f"{name}: got {len(feats)} of {count}")
    fc = {"type": "FeatureCollection", "source": f"{BASE}/{name}/FeatureServer/0",
          "fetched": time.strftime("%Y-%m-%d"),
          "data_last_edit": (meta.get("editingInfo") or {}).get("dataLastEditDate"),
          "features": feats}
    tmp = dest.with_suffix(".tmp")
    tmp.write_text(json.dumps(fc))
    tmp.rename(dest)
    print("wrote", dest.name, len(feats), flush=True)


def mirror_parcels(out):
    dest = out / "parcels" / "pwd_parcels_centroids.json"
    if dest.exists():
        print("skip parcels")
        return
    url = f"{BASE}/PWD_PARCELS/FeatureServer/0/query"
    count = get(url, {"where": "1=1", "returnCountOnly": "true", "f": "json"})["count"]
    rows, off = [], 0
    while off < count:
        d = get(url, {"where": "1=1", "outFields": "objectid,parcelid,brt_id,address,gross_area,Shape__Area",
                      "returnGeometry": "false", "returnCentroid": "true", "outSR": 4326,
                      "orderByFields": "objectid", "resultOffset": off,
                      "resultRecordCount": 2000, "f": "json"})
        for f in d["features"]:
            a, c = f["attributes"], f.get("centroid") or {}
            rows.append([a["objectid"], a["parcelid"], a["brt_id"], a["address"], a["gross_area"],
                         a["Shape__Area"], c.get("x"), c.get("y")])
        off += 2000
        if off % 40000 == 0:
            print(f"  parcels {len(rows)}/{count}", flush=True)
    if len(rows) != count:
        raise RuntimeError(f"parcels: got {len(rows)} of {count}")
    dest.write_text(json.dumps({"fetched": time.strftime("%Y-%m-%d"),
                                "columns": ["objectid", "parcelid", "brt_id", "address", "gross_area",
                                            "shape_area_m2_mercator", "lon", "lat"],
                                "rows": rows}))
    print("wrote parcels", len(rows), flush=True)


if __name__ == "__main__":
    out = Path(sys.argv[1])
    (out / "snapshots").mkdir(parents=True, exist_ok=True)
    (out / "parcels").mkdir(parents=True, exist_ok=True)
    for label, name in LAYERS:
        mirror_layer(label, name, out)
    mirror_parcels(out)
