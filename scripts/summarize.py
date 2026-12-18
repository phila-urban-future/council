#!/usr/bin/env python3
"""Plain-language summaries of bills, written by Claude from each bill's full text.

Each bill gets two:
  short    a label of a few words a reader can scan in a list ("Locking dumpsters required")
  summary  one or two sentences: what the bill does and who it affects

They go in summaries/summaries.csv, one row per file number, with the hash of the text they were made
from. A bill is summarized again only when its text changes, so reruns cost nothing for bills already done.

Summaries are machine-written and marked that way wherever the site shows them. The bill text stays the
record; a summary is a reading aid.

Usage:
  scripts/summarize.py 261011 260927          # these bills, now
  scripts/summarize.py --agendas-since 2026-11-01   # every bill on an agenda since that date
  scripts/summarize.py --all --batch          # backfill everything through the Batches API (half price)
  scripts/summarize.py --batch-results msgbatch_...  # collect a batch that was started earlier
  add --dry-run to list what would be summarized and stop

Credentials: run `ant auth login` once, or set ANTHROPIC_API_KEY (in CI, a repository secret).
"""
from __future__ import annotations

import argparse
import csv
import glob
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone

import anthropic
from pydantic import BaseModel, Field, ValidationError

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "summaries", "summaries.csv")
FIELDS = ["file_number", "short", "summary", "text_sha256", "model", "generated_utc"]
MODEL = "claude-opus-5-5"

SYSTEM = """You write plain-language summaries of Philadelphia City Council bills and resolutions for a public \
record of Council's work. Readers are residents, reporters and advocates scanning a meeting agenda.

From the bill text you are given, write two things:

short: a label of 2 to 6 words that says what the item is about, so a reader scanning a list knows at a glance. \
Lead with the subject, not the procedure. Good: "Locking dumpsters required", "Tax on robot deliveries", \
"ADU rules loosened citywide", "Rezoning near 52nd and Market", "Honoring a retiring teacher". Bad: "Amending \
Title 19", "An ordinance", "Authorizing the Commissioner".

summary: one or two sentences, at most 45 words, saying what the item would do and who or where it affects. \
Name the place for a rezoning, sale, encroachment or street change when the text gives it. Say what changes from \
the current rule when the text makes that clear.

Rules: describe, never judge. Use only what the text says; if it does not say something, leave it out. No \
sponsor names, no bill numbers, no "this bill" opener. Plain words a resident would use, not legal terms."""


class Summary(BaseModel):
    short: str = Field(description="2 to 6 words")
    summary: str = Field(description="One or two sentences, at most 45 words")


def bill_text(fn: str) -> str | None:
    """The bill's text file, front matter and all: the title, sections amended and attachments help."""
    hits = glob.glob(os.path.join(ROOT, "bill_text", "*", f"{fn}.md"))
    return open(hits[0], encoding="utf-8").read() if hits else None


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load() -> dict[str, dict]:
    if not os.path.exists(OUT):
        return {}
    with open(OUT, newline="", encoding="utf-8") as f:
        return {r["file_number"]: r for r in csv.DictReader(f)}


def save(rows: dict[str, dict]) -> None:
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        for fn in sorted(rows):
            w.writerow({k: rows[fn].get(k, "") for k in FIELDS})


def agenda_files(since: str) -> list[str]:
    path = os.path.join(ROOT, "data", "processed", "agenda_items.csv")
    with open(path, newline="", encoding="utf-8") as f:
        return sorted({r["file_number"] for r in csv.DictReader(f) if r["meeting_date"] >= since and r["file_number"]})


def all_files() -> list[str]:
    return sorted(os.path.splitext(os.path.basename(p))[0] for p in glob.glob(os.path.join(ROOT, "bill_text", "*", "*.md")))


def params(text: str) -> dict:
    """One request. Low effort: this is short summarization, not reasoning, and low keeps the backfill cheap."""
    return dict(
        model=MODEL,
        max_tokens=2000,
        system=SYSTEM,
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": {
            "type": "object",
            "properties": {"short": {"type": "string"}, "summary": {"type": "string"}},
            "required": ["short", "summary"],
            "additionalProperties": False,
        }}},
        messages=[{"role": "user", "content": text}],
    )


def parse(msg) -> Summary | None:
    if msg.stop_reason == "refusal":
        cat = msg.stop_details.category if msg.stop_details else None
        print(f"  declined ({cat})", file=sys.stderr)
        return None
    if msg.stop_reason == "max_tokens":
        print("  cut off at max_tokens", file=sys.stderr)
        return None
    text = next((b.text for b in msg.content if b.type == "text"), "")
    try:
        s = Summary.model_validate(json.loads(text))
    except (json.JSONDecodeError, ValidationError) as e:
        print(f"  unreadable reply: {e}", file=sys.stderr)
        return None
    s.short, s.summary = s.short.strip().rstrip("."), s.summary.strip()
    return s if s.short and s.summary else None


def row(fn: str, text: str, s: Summary) -> dict:
    return {"file_number": fn, "short": s.short, "summary": s.summary, "text_sha256": sha(text), "model": MODEL,
            "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}


def run_now(client: anthropic.Anthropic, todo: dict[str, str], rows: dict[str, dict]) -> None:
    for i, (fn, text) in enumerate(todo.items(), 1):
        print(f"[{i}/{len(todo)}] {fn}", file=sys.stderr)
        try:
            # On a policy decline, the API retries the same request on a fallback model it picks.
            msg = client.beta.messages.create(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **params(text))
        except anthropic.BadRequestError as e:
            print(f"  bad request: {e.message}", file=sys.stderr)
            continue
        except anthropic.APIStatusError as e:
            print(f"  API error {e.status_code}: {e.message}", file=sys.stderr)
            continue
        except anthropic.APIConnectionError:
            print("  network error; stopping, rerun to continue", file=sys.stderr)
            break
        s = parse(msg)
        if s:
            rows[fn] = row(fn, text, s)
            save(rows)  # after each one, so a stopped run keeps what it finished


def run_batch(client: anthropic.Anthropic, todo: dict[str, str]) -> str:
    from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
    from anthropic.types.messages.batch_create_params import Request

    batch = client.messages.batches.create(requests=[
        Request(custom_id=fn.replace(".", "_"), params=MessageCreateParamsNonStreaming(**params(text)))
        for fn, text in todo.items()
    ])
    print(f"Started batch {batch.id} with {len(todo)} bills. Collect it with: scripts/summarize.py --batch-results {batch.id}")
    return batch.id


def collect(client: anthropic.Anthropic, batch_id: str, rows: dict[str, dict]) -> None:
    while (b := client.messages.batches.retrieve(batch_id)).processing_status != "ended":
        print(f"waiting: {b.request_counts.processing} still processing", file=sys.stderr)
        time.sleep(60)
    done = failed = 0
    for r in client.messages.batches.results(batch_id):
        fn = r.custom_id.replace("_", ".")
        text = bill_text(fn)
        s = parse(r.result.message) if r.result.type == "succeeded" and text else None
        if s:
            rows[fn] = row(fn, text, s)
            done += 1
        else:
            failed += 1
            print(f"{fn}: {r.result.type}", file=sys.stderr)
    save(rows)
    print(f"Saved {done} summaries; {failed} to retry (rerun the same command without --batch-results).")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="*", help="file numbers")
    ap.add_argument("--agendas-since", metavar="DATE", help="every bill on an agenda on or after this date")
    ap.add_argument("--all", action="store_true", help="every bill with text")
    ap.add_argument("--batch", action="store_true", help="send through the Batches API (half price, done within a day)")
    ap.add_argument("--batch-results", metavar="ID", help="collect a batch started earlier")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    rows = load()
    client = anthropic.Anthropic()
    if a.batch_results:
        collect(client, a.batch_results, rows)
        return

    files = a.files or (agenda_files(a.agendas_since) if a.agendas_since else all_files() if a.all else [])
    if not files:
        ap.error("name file numbers, --agendas-since DATE or --all")
    todo, missing = {}, []
    for fn in files:
        text = bill_text(fn)
        if text is None:
            missing.append(fn)
        elif rows.get(fn, {}).get("text_sha256") != sha(text):
            todo[fn] = text
    print(f"{len(todo)} to summarize, {len(files) - len(todo) - len(missing)} already current, {len(missing)} with no text yet", file=sys.stderr)
    if a.dry_run or not todo:
        return
    if a.batch:
        run_batch(client, todo)
    else:
        run_now(client, todo, rows)


if __name__ == "__main__":
    main()
