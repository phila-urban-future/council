"""Mirror auxiliary layers (streets, planning districts, council districts). Same politeness as fetch.py."""
import json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from zoning_history_fetch import BASE, get

AUX = [("Proposed_Zoning_Implementation_Public", "*"), ("ProposedZoning_Implementation_Public_View", "*"),
       ("HistoricalRemapping", "*"), ("Remappings", "*"), ("2035FocusAreas/1", "*"), ("Phila2035WebMap_WFL1", "*"),
       ("North_ProposedZoning", "*"), ("North_ExistingZoning", "*"), ("ProposedZoning", "*"), ("ProposedZoning_Mapboard", "*"),
       ("AdamsAvenue_ProposedZoning", "*"), ("BroadandErie_ProposedZoning", "*"), ("DelawareAveFIshtown_ProposedZoning", "*"),
       ("Kensington_ProposedZoning", "*"), ("NorthPhillyStation_ProposedZoning", "*"), ("WashingtonAve_ProposedZoning", "*"),
       ("WestMarketStreet_ProposedZoning", "*"), ("PropZoning_CarrollPark", "*"), ("ProposedZoning_AlteredSouth01", "*"),
       ("Zoning_Overlays", "*"), ("Street_Centerline", "pre_dir,st_name,st_type"), ("Planning_Districts", "dist_name,abbrev"),
       ("Council_Districts_2016", "DISTRICT"), ("Council_Districts_2024", "district")]
out = Path(sys.argv[1]) / "aux"; out.mkdir(exist_ok=True)
for name, fields in AUX:
  try:
    svc, _, lid = name.partition("/")
    lid = lid or "0"
    dest = out / f"{svc}__{lid}.geojson"
    if dest.exists(): continue
    url = f"{BASE}/{svc}/FeatureServer/{lid}/query"
    count = get(url, {"where": "1=1", "returnCountOnly": "true", "f": "json"})["count"]
    feats, off = [], 0
    while off < count:
        d = get(url, {"where": "1=1", "outFields": fields, "outSR": 4326, "f": "geojson",
                      "resultOffset": off, "resultRecordCount": 2000})
        if not d["features"]: break
        feats += d["features"]; off += len(d["features"])
    if len(feats) != count:
        raise RuntimeError(f"got {len(feats)} of {count}")
    dest.write_text(json.dumps({"type": "FeatureCollection", "source": url, "fetched": time.strftime("%Y-%m-%d"),
                                "count": count, "crs": "EPSG:4326", "features": feats}))
    print("wrote", name, len(feats), flush=True)
  except Exception as e:  # noqa: BLE001
    print("FAILED", name, e, flush=True)
