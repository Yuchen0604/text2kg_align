"""
collect_2hop_qids.py

Scan all processed JSON files in ts_data_processed, collect every object_id
that is a Wikidata Q-entity, deduplicate, and write to 2hop_qids_to_fetch.txt.

Usage:
    python collect_2hop_qids.py

Output:
    C:\\Users\\yuche\\Desktop\\Wiki-S2T\\2hop_qids_to_fetch.txt
"""

import os
import json
import re
from pathlib import Path

# ── Config ────────────────────────────────────────────────────────────────────
PROCESSED_DIR = r"C:\Users\yuche\Desktop\Wiki-S2T\ts_data_processed"
OUTPUT_FILE   = r"C:\Users\yuche\Desktop\Wiki-S2T\2hop_qids_to_fetch.txt"


def is_q_entity(qid: str) -> bool:
    return bool(re.match(r"^Q\d+$", str(qid)))


def main():
    processed_dir = Path(PROCESSED_DIR)
    all_object_ids: set[str] = set()

    json_files = list(processed_dir.rglob("*.json"))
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

        # data is a list of sentence records
        if not isinstance(data, list):
            skipped += 1
            continue

        for record in data:
            for triple in record.get("triples", []):
                obj_id = triple.get("object_id", "")
                if is_q_entity(obj_id):
                    all_object_ids.add(obj_id)

    # Write output, one QID per line, sorted
    output_path = Path(OUTPUT_FILE)
    sorted_qids = sorted(all_object_ids, key=lambda x: int(x[1:]))
    output_path.write_text("\n".join(sorted_qids), encoding="utf-8")

    print(f"Done.")
    print(f"  Total unique Q-entity object IDs : {len(sorted_qids)}")
    print(f"  Skipped files                    : {skipped}")
    print(f"  Output written to                : {OUTPUT_FILE}")
    print(f"\nNext step: upload {OUTPUT_FILE} to server, then run fetch_2hop_triples.py")


if __name__ == "__main__":
    main()