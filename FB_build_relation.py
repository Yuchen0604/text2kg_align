"""
build_relations_csv.py

Scans all re_data/{category}.jsonl files, collects all unique relations
(predicate_id, predicate_label), reuses descriptions from an existing
predicate_descriptions.csv, and fetches missing ones from the Wikidata
MediaWiki Action API.

Output:
  re_data_relations.csv  -- all relations found in re_data with descriptions
  build_relations.log    -- log of API queries and results

Usage:
  python build_relations_csv.py --re_data_dir re_data
  python build_relations_csv.py \
      --re_data_dir re_data \
      --existing_csv predicate_descriptions.csv \
      --output re_data_relations.csv
"""

import argparse
import csv
import json
import logging
import os
import sys
import time

import requests


CATEGORIES = [
    "album", "film", "human", "river", "mountain", "building",
    "business", "human_settlement", "literary_work", "chemical",
    "asteroid", "gene",
]

API_URL = "https://www.wikidata.org/w/api.php"
USER_AGENT = "Text2KG-DB/1.0 (yuchen.zhou@tum.de)"
BATCH_SIZE = 50
SLEEP_SEC = 1.0


# ── Logging ───────────────────────────────────────────────────────────────────

def setup_logging(log_path):
    logger = logging.getLogger()
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", "%Y-%m-%d %H:%M:%S")
    fh = logging.FileHandler(log_path, mode="w", encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)
    ch = logging.StreamHandler(sys.stdout)
    ch.setFormatter(fmt)
    logger.addHandler(ch)


# ── CSV helpers ───────────────────────────────────────────────────────────────

def load_existing_csv(csv_path):
    """Load existing predicate_descriptions.csv. Returns {pid -> description}."""
    if not csv_path or not os.path.exists(csv_path):
        return {}
    cache = {}
    with open(csv_path, "r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            pid = row.get("predicate_id", "").strip()
            desc = (row.get("predicate_description") or "").strip()
            if pid:
                cache[pid] = desc
    logging.info("Loaded %d predicate descriptions from existing CSV.", len(cache))
    return cache


def write_output_csv(output_path, rows):
    """Write final relations CSV sorted by predicate_id."""
    rows_sorted = sorted(rows, key=lambda r: r["predicate_id"])
    with open(output_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["predicate_id", "predicate_label", "predicate_description"]
        )
        writer.writeheader()
        writer.writerows(rows_sorted)
    logging.info("Output written to: %s (%d relations)", output_path, len(rows_sorted))


# ── Wikidata API ──────────────────────────────────────────────────────────────

def fetch_descriptions_batch(pids):
    """Fetch English descriptions for a batch of PIDs. Returns {pid -> desc}."""
    params = {
        "action": "wbgetentities",
        "ids": "|".join(pids),
        "props": "descriptions",
        "languages": "en",
        "format": "json",
    }
    headers = {"User-Agent": USER_AGENT}
    resp = requests.get(API_URL, params=params, headers=headers, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    results = {pid: "" for pid in pids}
    for pid, entity in data.get("entities", {}).items():
        desc = entity.get("descriptions", {}).get("en", {}).get("value", "")
        if pid in results:
            results[pid] = desc
    return results


# ── Core ──────────────────────────────────────────────────────────────────────

def collect_relations(re_data_dir, categories):
    """Scan all re_data files and collect unique (pid, plabel) pairs."""
    relations = {}  # pid -> plabel (last seen label wins)
    for category in categories:
        filepath = os.path.join(re_data_dir, f"{category}.jsonl")
        if not os.path.exists(filepath):
            logging.warning("File not found, skipping: %s", filepath)
            continue
        with open(filepath, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                record = json.loads(line)
                for triple in record.get("triples", []):
                    pid = triple.get("predicate_id", "").strip()
                    plabel = triple.get("predicate_label", "").strip()
                    if pid and pid not in relations:
                        relations[pid] = plabel
    logging.info("Collected %d unique relations from re_data.", len(relations))
    return relations


def fetch_missing(missing_pids, pid_to_label):
    """Fetch descriptions for missing PIDs from Wikidata API."""
    desc_cache = {}
    batches = [
        missing_pids[i:i + BATCH_SIZE]
        for i in range(0, len(missing_pids), BATCH_SIZE)
    ]
    logging.info("Fetching %d missing predicates in %d batches.", len(missing_pids), len(batches))

    found = 0
    not_found = 0
    errors = 0

    for batch_num, batch in enumerate(batches, 1):
        logging.info("Batch %d/%d (%d predicates)...", batch_num, len(batches), len(batch))
        try:
            results = fetch_descriptions_batch(batch)
            for pid, desc in results.items():
                desc_cache[pid] = desc
                if desc:
                    found += 1
                    logging.info(
                        "  %s (%s) -> %s",
                        pid, pid_to_label.get(pid, ""),
                        desc[:80] + "..." if len(desc) > 80 else desc
                    )
                else:
                    not_found += 1
                    logging.warning("  %s (%s) -> no description found", pid, pid_to_label.get(pid, ""))
        except Exception as e:
            logging.error("  Batch %d failed: %s", batch_num, e)
            for pid in batch:
                desc_cache[pid] = ""
            errors += len(batch)

        if batch_num < len(batches):
            time.sleep(SLEEP_SEC)

    logging.info(
        "API fetch complete. Found: %d, Not found: %d, Errors: %d",
        found, not_found, errors
    )
    return desc_cache


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--re_data_dir", default="re_data")
    parser.add_argument(
        "--existing_csv", default="predicate_descriptions.csv",
        help="Path to existing predicate_descriptions.csv to reuse"
    )
    parser.add_argument("--output", default="re_data_relations.csv")
    parser.add_argument("--log", default="build_relations.log")
    parser.add_argument("--categories", nargs="+", default=CATEGORIES)
    args = parser.parse_args()

    setup_logging(args.log)
    logging.info("Starting build_relations_csv.")

    # Step 1: load existing descriptions
    existing_desc = load_existing_csv(args.existing_csv)

    # Step 2: collect all relations in re_data
    relations = collect_relations(args.re_data_dir, args.categories)

    # Step 3: find which pids are missing from existing CSV
    missing_pids = [
        pid for pid in relations
        if pid not in existing_desc or existing_desc[pid] == ""
    ]
    logging.info(
        "%d relations in re_data, %d already have descriptions, %d need fetching.",
        len(relations),
        len(relations) - len(missing_pids),
        len(missing_pids),
    )

    # Step 4: fetch missing ones from Wikidata API
    fetched_desc = {}
    if missing_pids:
        fetched_desc = fetch_missing(missing_pids, relations)

    # Step 5: build output rows
    rows = []
    for pid, plabel in relations.items():
        if pid in existing_desc and existing_desc[pid]:
            desc = existing_desc[pid]
        elif pid in fetched_desc:
            desc = fetched_desc[pid]
        else:
            desc = ""
        rows.append({
            "predicate_id": pid,
            "predicate_label": plabel,
            "predicate_description": desc,
        })

    # Step 6: write output
    write_output_csv(args.output, rows)
    logging.info("Done.")


if __name__ == "__main__":
    main()