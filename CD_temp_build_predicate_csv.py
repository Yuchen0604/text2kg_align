"""
build_predicate_csv.py

Scan all JSON files in ts_data_2hop, extract predicate_id, predicate_label,
predicate_description from 1-hop triples, deduplicate, and save to
ts_data_2hop/predicate_descriptions.csv.

Usage:
    python CD_temp_build_predicate_csv.py --input_dir C:/Users/yuche/Desktop/Wiki-S2T/ts_data_2hop
"""

import argparse
import csv
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input_dir", required=True,
                        help="Path to ts_data_2hop/")
    args = parser.parse_args()

    input_dir  = Path(args.input_dir)
    output_csv = input_dir / "predicate_descriptions.csv"

    predicate_map = {}   # predicate_id -> {predicate_id, predicate_label, predicate_description}

    json_files = list(input_dir.rglob("*.json"))
    print(f"Found {len(json_files)} JSON files. Scanning...")

    skipped = 0
    for filepath in json_files:
        try:
            with open(filepath, encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            print(f"  [WARN] Could not read {filepath}: {e}")
            skipped += 1
            continue

        if not isinstance(data, list):
            skipped += 1
            continue

        for record in data:
            for triple in record.get("triples", []):
                pid   = triple.get("predicate_id", "").strip()
                plbl  = triple.get("predicate_label", "").strip()
                pdesc = (triple.get("predicate_description") or "").strip()

                if not pid:
                    continue
                if pid not in predicate_map:
                    predicate_map[pid] = {
                        "predicate_id":          pid,
                        "predicate_label":       plbl,
                        "predicate_description": pdesc,
                    }

    # Write CSV sorted by predicate_id
    sorted_rows = sorted(predicate_map.values(), key=lambda x: x["predicate_id"])
    with open(output_csv, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["predicate_id", "predicate_label", "predicate_description"])
        writer.writeheader()
        writer.writerows(sorted_rows)

    print(f"\nDone.")
    print(f"  Unique predicates saved : {len(sorted_rows)}")
    print(f"  Skipped files           : {skipped}")
    print(f"  Output CSV              : {output_csv}")


if __name__ == "__main__":
    main()