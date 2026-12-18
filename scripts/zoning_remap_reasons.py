"""Bank the planning department's stated reason for each remapping.

The City's remapping tracking layers record, per remapping, where it came from (a district
plan, an applicant, Council, the community) and the plan reasoning: Corrective (zoning brought
in line with what is there), Advance (zoning changed to bring about the plan), or Mixed.
This gathers those fields from every layer that has them into zoning_history/remap_reasons.csv,
one row per remapping per layer, with the bill number where the City recorded one or where the
remapping's name matches the City's rezoning-bill layer.
"""
import json
import re
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from zoning_history import DATA, OUT  # noqa: E402

LAYERS = {  # layer: {our column: their field}
    "Remappings": dict(remap_name="Remap_Name", location="Location", planning_district="District",
                       council_district="CD_2016", origination="Origin", plan_reason="PlanReason",
                       existing_zoning="Ex_Zoning", proposed_zoning="Pr_Zoning", acres="SUM_Acre",
                       date_requested="DateReqPro", bill="Bill_No", introduced="Intro_Date",
                       planning_commission="Comm_Date", rules="Rules", mayor_signed="MayorSign", status="Status"),
}
TRACK = dict(remap_name="Remapping_Name", location="Location", planning_district="PD", origination="Origination",
             plan_reason="Plan_Reasoning", priority="Priority", existing_zoning="ExistCode", proposed_zoning="PropZone",
             acres="Acre", date_requested="Date_Req_or_Prop", bill="Bill_Number", introduced="Introduction",
             planning_commission="Planning_Commission", rules="Rules", mayor_signed="Mayor_Signed", status="ReMap_Status")
for name in ("ProposedZoning_Mapboard", "ProposedZoning_AlteredSouth01", "PropZoning_CarrollPark"):
    LAYERS[name] = TRACK
DATES = ["date_requested", "introduced", "planning_commission", "rules", "mayor_signed"]
REASON = {"mix": "Mixed", "mixed": "Mixed", "advance": "Advance", "corrective": "Corrective",
          "not applicable": "Not applicable", "": ""}


def clean_bill(v) -> str:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return ""
    s = str(v).strip().upper()
    s = re.sub(r"\.0$", "", s)
    return s.zfill(6) if s.isdigit() else s


def uniq(x):
    return "; ".join(sorted({str(v).strip() for v in x if v is not None and str(v).strip() not in ("", "nan", "None")}))


def main():
    aux = DATA / "aux"
    frames = []
    for layer, fmap in LAYERS.items():
        d = pd.DataFrame([f["properties"] for f in json.load(open(aux / f"{layer}__0.geojson"))["features"]])
        t = pd.DataFrame({k: d[v] if v in d else None for k, v in fmap.items()})
        t.insert(0, "source_layer", layer)
        for c in DATES:
            t[c] = pd.to_datetime(pd.to_numeric(t[c], errors="coerce"), unit="ms").dt.date.astype(str).replace("NaT", "")
        t["bill"] = t.bill.map(clean_bill)
        t["plan_reason"] = t.plan_reason.fillna("").map(lambda s: REASON.get(str(s).strip().lower(), str(s).strip()))
        t["remap_name"] = t.remap_name.fillna("").str.strip()
        t["acres"] = pd.to_numeric(t.acres, errors="coerce")
        agg = {c: uniq for c in t.columns if c not in ("source_layer", "remap_name", "bill", "acres")}
        agg["acres"] = lambda x: round(x.sum(), 2) if x.notna().any() else ""
        g = t.groupby(["source_layer", "remap_name", "bill"], dropna=False).agg(agg).reset_index()
        g["polygons"] = t.groupby(["source_layer", "remap_name", "bill"], dropna=False).size().values
        frames.append(g)
    r = pd.concat(frames, ignore_index=True)
    r["bill_source"] = r.bill.map(lambda b: "layer" if b else "")
    # Fill missing bill numbers from the City's rezoning-bill layer, by exact remapping name.
    dv = pd.DataFrame([f["properties"] for f in json.load(open(aux / "ProposedZoning_Implementation_Public_View__0.geojson"))["features"]])
    dv["n"] = dv.Remapping_Name.fillna("").str.strip().str.lower()
    names = dv[dv.n != ""].groupby("n").Bill_Number_TXT.agg(lambda x: sorted(set(x.dropna())))
    for i, row in r[r.bill == ""].iterrows():
        hit = names.get(row.remap_name.lower(), [])
        if len(hit) == 1:
            r.loc[i, ["bill", "bill_source"]] = [hit[0], "name_match"]
        elif len(hit) > 1:
            r.loc[i, ["bill", "bill_source"]] = [";".join(hit), "name_match_several"]
    cols = ["source_layer", "remap_name", "location", "planning_district", "council_district", "origination",
            "plan_reason", "priority", "existing_zoning", "proposed_zoning", "acres", "polygons", "status", "bill",
            "bill_source", "date_requested", "introduced", "planning_commission", "rules", "mayor_signed"]
    r = r.reindex(columns=cols).sort_values(["source_layer", "remap_name"])
    r.to_csv(OUT / "remap_reasons.csv", index=False)
    print(len(r), "remappings;", (r.bill != "").sum(), "with a bill")
    print(r.groupby(["source_layer", "plan_reason"]).size().unstack(fill_value=0))
    print(r.bill_source.value_counts().to_dict())


if __name__ == "__main__":
    main()
