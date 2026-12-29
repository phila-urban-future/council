"""Stage 7b: the earlier versions of every amended bill and resolution.

harvest_text.py keeps the latest text. An amended item also has the text it was introduced with, and one more for
each time it was amended. Legistar still serves them all through the version list on the full-text page, so a
comparison of two versions shows what an amendment changed.

Output: one committed JSON per earlier version, data/bill_text_versions/<file_number>.v<version>.json, in the same
markup as data/bill_text/. The version already held in data/bill_text/ is not repeated. An earlier version does
not change, so each is fetched once. A version with no text on the web page is recorded with an empty `markup`.

Newest items first. The weekly run covers the current Council term. Legistar keeps older ones, so they are not copied
until someone needs them.

    python harvest_versions.py --since 2024
    python harvest_versions.py --files 260690-A
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

import harvest_text as ht
import polite

OUT_DIR = Path("data/bill_text_versions")
LIST = "ctl00$ContentPlaceHolder1$lstVersion2"


def out_path(file_number: str, version: str) -> Path:
    return OUT_DIR / f"{ht.out_path(file_number).stem}.v{re.sub(r'[^A-Za-z0-9]', '_', version)}.json"


def wanted(rec: dict) -> list[str]:
    """The versions of an item that no file holds yet."""
    versions = rec.get("versions") or []
    if len(versions) < 2:
        return []
    # When the certified copy or another PDF was read instead of the page, bill_text/ does not hold the page's version.
    held = rec.get("version") if rec.get("source") == "web_full_text" else None
    return [v for v in versions if v != held and not out_path(rec["file_number"], v).exists()]


def newest_first(rec: dict) -> tuple:
    year, rest = rec["file_number"][:2], rec["file_number"][2:]
    return (int(year) if year.isdigit() else -1, rest)


def form_fields(page: str) -> dict[str, str]:
    """The page's hidden fields, which Legistar needs back to answer a choice from the version list."""
    out = {}
    for tag in re.findall(r"<input\b[^>]*>", page):
        a = dict(re.findall(r'([\w-]+)="([^"]*)"', tag))
        if a.get("type") == "hidden" and a.get("name"):
            out[html.unescape(a["name"])] = html.unescape(a.get("value", ""))
    return out


def choose(url: str, fields: dict[str, str], version: str) -> str:
    data = urllib.parse.urlencode({**fields, "__EVENTTARGET": LIST, "__EVENTARGUMENT": "", LIST: version}).encode()
    polite.throttle()
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers={"User-Agent": ht.UA}), timeout=120) as r:
        return polite.checked(r.read().decode("utf-8", "ignore"), url)


def to_record(rec: dict, version: str, page: str) -> dict:
    p = ht.parse_page(page)
    # Never store one version's text under another's number.
    if p["version"] != version:
        raise ValueError(f"asked for version {version}, got {p['version'] or 'none'}")
    markup = "" if ht.is_placeholder(p["markup"]) else p["markup"]
    return {"file_number": rec["file_number"], "version": version, "url": rec["url"], "retrieved": date.today().isoformat(),
            **ht.describe(markup), "sha256": hashlib.sha256(markup.encode()).hexdigest(), "markup": markup}


def write(rec: dict) -> None:
    path = out_path(rec["file_number"], rec["version"])
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(rec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--files", nargs="*", help="Specific file numbers")
    ap.add_argument("--since", type=int, default=0, help="Only items filed in or after this year")
    ap.add_argument("--limit", type=int, default=0, help="Fetch at most about N versions this run")
    args = ap.parse_args(argv)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for tmp in OUT_DIR.glob("*.json.tmp"):
        tmp.unlink()  # a write a stopped run left unfinished

    recs = [json.loads(f.read_text(encoding="utf-8")) for f in ht.OUT_DIR.glob("*.json")]
    todo = [(r, w) for r in sorted(recs, key=newest_first, reverse=True)
            if (not args.files or r["file_number"] in args.files) and 2000 + newest_first(r)[0] >= args.since and (w := wanted(r))]
    left = sum(len(w) for _, w in todo)
    print(f"earlier versions: {left} not held yet", flush=True)
    got = 0
    errors: list[str] = []
    for rec, versions in todo:
        if polite.out_of_time() or (args.limit and got >= args.limit):
            break
        # A blocked or broken source: stop asking.
        if len(errors) >= 10 and len(errors) > got:
            break
        try:
            page = ht.fetch(rec["url"])
            if page is None:
                raise ValueError("fetch failed")
            fields = form_fields(polite.checked(page, rec["url"]))
            for v in versions:
                current = ht.parse_page(page)["version"] == v
                write(to_record(rec, v, page if current else choose(rec["url"], fields, v)))
                got += 1
        except Exception as e:  # one bad page must not stop the run; the next run tries it again
            errors.append(f"{rec['file_number']}: {type(e).__name__}: {e}")
    for e in errors[:20]:
        print("  " + e)
    print(f"earlier versions: {got} saved, {len(errors)} items failed, {left - got} left for a later run")
    return 1 if polite.too_many_failed(len(errors), got + len(errors)) else 0


if __name__ == "__main__":
    sys.exit(main())
