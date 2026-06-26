"""
enrich_2hop_predicate_desc.py

For each file in ts_data_2hop, add predicate_description to triples_2hop
entries. Looks up predicate_descriptions.csv first; falls back to Wikidata
MediaWiki Action API for missing ones (batch queries), and updates the CSV.

Usage:
    # All categories
    python enrich_2hop_predicate_desc.py --input_dir C:/Users/yuche/Desktop/Wiki-S2T/ts_data_2hop

    # Single category
    python enrich_2hop_predicate_desc.py --input_dir C:/Users/yuche/Desktop/Wiki-S2T/ts_data_2hop --category album
"""

import argparse
import csv
import json
import logging
import sys
import time
import requests
from pathlib import Path


API_URL    = "https://www.wikidata.org/w/api.php"
USER_AGENT = "Text2KG-DB/1.0 (yuchen.zhou@tum.de)"
BATCH_SIZE = 50
SLEEP_SEC  = 1.0    # polite delay between batches


# ── Logging ───────────────────────────────────────────────────────────────────

def setup_logging(log_dir: Path) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "predicate_enrichment_2hop.log"
    logger = logging.getLogger()
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", "%Y-%m-%d %H:%M:%S")
    fh = logging.FileHandler(log_file, mode="a", encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)
    ch = logging.StreamHandler(sys.stdout)
    ch.setFormatter(fmt)
    logger.addHandler(ch)


# ── Wikidata Action API ───────────────────────────────────────────────────────

def fetch_descriptions_batch(pids: list) -> dict:
    """
    Fetch English descriptions for a batch of PIDs via wbgetentities.
    Returns {pid -> description_string}.
    """
    params = {
        "action":    "wbgetentities",
        "ids":       "|".join(pids),
        "props":     "descriptions",
        "languages": "en",
        "format":    "json",
    }
    headers = {"User-Agent": USER_AGENT}
    resp    = requests.get(API_URL, params=params, headers=headers, timeout=30)
    resp.raise_for_status()
    data    = resp.json()
    results = {pid: "" for pid in pids}
    for pid, entity in data.get("entities", {}).items():
        desc = entity.get("descriptions", {}).get("en", {}).get("value", "")
        if pid in results:
            results[pid] = desc
    return results


# ── CSV helpers ───────────────────────────────────────────────────────────────

def load_predicate_csv(csv_path: Path) -> dict:
    """Return {predicate_id -> predicate_description}."""
    if not csv_path.exists():
        return {}
    cache = {}
    with open(csv_path, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            pid  = row.get("predicate_id", "").strip()
            desc = row.get("predicate_description") or ""
            if pid:
                cache[pid] = desc.strip()
    return cache


def append_to_predicate_csv(csv_path: Path, rows: list) -> None:
    """Append multiple {predicate_id, predicate_label, predicate_description} rows."""
    write_header = not csv_path.exists()
    with open(csv_path, "a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["predicate_id", "predicate_label", "predicate_description"])
        if write_header:
            writer.writeheader()
        writer.writerows(rows)


# ── Core ──────────────────────────────────────────────────────────────────────

def enrich_category(cat_dir: Path, csv_path: Path) -> dict:
    """
    Enrich all JSON files in cat_dir. Returns stats dict.
    Strategy:
      1. Scan all files, collect all missing PIDs not in CSV
      2. Batch query Wikidata Action API for missing PIDs
      3. Write new results to CSV
      4. Apply all descriptions to files and save
    """
    json_files = sorted(cat_dir.glob("*.json"))
    logging.info("  [%s] %d files to process", cat_dir.name, len(json_files))

    desc_cache = load_predicate_csv(csv_path)

    stats = {
        "entities":      len(json_files),
        "api_queried":   0,
        "api_found":     0,
        "api_not_found": 0,
        "api_error":     0,
    }

    # ── Pass 1: load all data, find missing PIDs ──────────────────────────────
    all_data = {}    # filepath -> data
    missing  = {}    # pid -> label

    for filepath in json_files:
        try:
            with open(filepath, encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            logging.warning("  Could not read %s: %s", filepath.name, e)
            continue
        all_data[filepath] = data

        for record in data:
            for triple in record.get("triples_2hop", []):
                pid  = triple.get("predicate_id", "").strip()
                plbl = triple.get("predicate_label", "").strip()
                if pid and pid not in desc_cache and pid not in missing:
                    missing[pid] = plbl

    logging.info("  Missing predicates to fetch: %d", len(missing))

    # ── Pass 2: batch query Wikidata ──────────────────────────────────────────
    missing_pids = list(missing.keys())
    batches      = [missing_pids[i:i+BATCH_SIZE] for i in range(0, len(missing_pids), BATCH_SIZE)]

    for batch_num, batch in enumerate(batches, 1):
        logging.info("  API batch %d/%d (%d predicates)", batch_num, len(batches), len(batch))
        stats["api_queried"] += len(batch)
        try:
            results  = fetch_descriptions_batch(batch)
            new_rows = []
            for pid, desc in results.items():
                desc_cache[pid] = desc
                new_rows.append({
                    "predicate_id":          pid,
                    "predicate_label":       missing[pid],
                    "predicate_description": desc,
                })
                if desc:
                    stats["api_found"] += 1
                    logging.info("    %s -> %s", pid, desc[:60] + "..." if len(desc) > 60 else desc)
                else:
                    stats["api_not_found"] += 1
                    logging.warning("    %s -> no description found", pid)
            append_to_predicate_csv(csv_path, new_rows)

        except Exception as e:
            logging.error("  Batch %d failed: %s", batch_num, e)
            stats["api_error"] += len(batch)
            for pid in batch:
                desc_cache[pid] = ""

        if batch_num < len(batches):
            time.sleep(SLEEP_SEC)

    # ── Pass 3: apply descriptions and write files ────────────────────────────
    for filepath, data in all_data.items():
        modified = False
        for record in data:
            for triple in record.get("triples_2hop", []):
                pid = triple.get("predicate_id", "").strip()
                if not pid:
                    continue
                if not triple.get("predicate_description"):
                    triple["predicate_description"] = desc_cache.get(pid, "")
                    modified = True
        if modified:
            with open(filepath, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)

    return stats


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input_dir", required=True,
                        help="Path to ts_data_2hop/")
    parser.add_argument("--category", default=None,
                        help="Single category to process (e.g. album). "
                             "If omitted, all subdirectories are processed.")
    args = parser.parse_args()

    input_dir = Path(args.input_dir)
    csv_path  = input_dir / "predicate_descriptions.csv"

    setup_logging(input_dir / "logs")

    if args.category:
        categories = [args.category]
    else:
        categories = sorted([
            d.name for d in input_dir.iterdir()
            if d.is_dir() and not d.name.startswith(".")
        ])
    logging.info("Categories to process: %s", categories)

    all_stats = {}

    for category in categories:
        cat_dir = input_dir / category
        if not cat_dir.exists():
            logging.warning("Category directory not found: %s, skipping.", cat_dir)
            continue
        logging.info("=== Processing category: %s ===", category)
        stats = enrich_category(cat_dir, csv_path)
        all_stats[category] = stats

    # Summary
    logging.info("=" * 60)
    logging.info("SUMMARY")
    logging.info("=" * 60)
    total_api   = 0
    total_found = 0
    total_not   = 0
    total_err   = 0
    for cat, s in all_stats.items():
        logging.info(
            "  %-20s entities: %d | API queried: %d | found: %d | not found: %d | errors: %d",
            cat, s["entities"], s["api_queried"], s["api_found"], s["api_not_found"], s["api_error"]
        )
        total_api   += s["api_queried"]
        total_found += s["api_found"]
        total_not   += s["api_not_found"]
        total_err   += s["api_error"]

    total_preds = len(load_predicate_csv(csv_path))
    logging.info("  Total unique predicates in CSV : %d", total_preds)
    logging.info("  Total API queries this run     : %d", total_api)
    logging.info("  Found                          : %d", total_found)
    logging.info("  Not found                      : %d", total_not)
    logging.info("  Errors                         : %d", total_err)
    logging.info("Done.")


if __name__ == "__main__":
    main()