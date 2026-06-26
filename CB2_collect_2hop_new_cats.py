"""
collect_2hop_qids_new_categories.py

Scan raw triple files for new categories, collect Q-entity object IDs,
and update the existing 2hop_qids_to_fetch.txt with new QIDs.

Usage:
    python collect_2hop_qids_new_categories.py

Output:
    2hop_qids_to_fetch.txt       (updated, full list)
    2hop_qids_new_only.txt       (only newly added QIDs, for incremental fetch)
"""

import json
import re
from pathlib import Path

# ── Config ────────────────────────────────────────────────────────────────────
ROOT         = Path(r"C:\Users\yuche\Desktop\Wiki-S2T")
NEW_CATS     = ["asteroid", "chemical", "gene", "mountain"]
EXISTING_FILE = ROOT / "2hop_qids_to_fetch.txt"
NEW_ONLY_FILE = ROOT / "2hop_qids_new_only.txt"


def is_q_entity(qid: str) -> bool:
    return bool(re.match(r"^Q\d+$", str(qid)))


def main():
    # Load existing QIDs
    if EXISTING_FILE.exists():
        existing_qids = set(EXISTING_FILE.read_text(encoding="utf-8").splitlines())
        existing_qids = {q.strip() for q in existing_qids if q.strip()}
    else:
        existing_qids = set()
    print(f"Existing QIDs loaded: {len(existing_qids)}")

    # Scan new categories
    new_qids: set[str] = set()
    total_files = 0
    skipped = 0

    for category in NEW_CATS:
        cat_root = ROOT / f"{category}_round_1"
        if not cat_root.exists():
            print(f"[WARN] Directory not found: {cat_root}, skipping.")
            continue

        # Find all QID_triples.json files
        triple_files = list(cat_root.rglob("*_triples.json"))
        print(f"  [{category}] Found {len(triple_files)} triple files.")
        total_files += len(triple_files)

        for filepath in triple_files:
            try:
                with open(filepath, encoding="utf-8") as f:
                    triples = json.load(f)
            except Exception as e:
                print(f"    [WARN] Could not read {filepath}: {e}")
                skipped += 1
                continue

            if not isinstance(triples, list):
                skipped += 1
                continue

            for triple in triples:
                obj_id = triple.get("object_id", "")
                if is_q_entity(obj_id):
                    new_qids.add(obj_id)

    # Find truly new QIDs (not in existing)
    truly_new = new_qids - existing_qids
    print(f"\nTotal triple files scanned : {total_files}")
    print(f"Skipped files              : {skipped}")
    print(f"Unique Q-entity objects    : {len(new_qids)}")
    print(f"Already in existing list   : {len(new_qids & existing_qids)}")
    print(f"Truly new QIDs             : {len(truly_new)}")

    # Update existing file
    all_qids = sorted(existing_qids | truly_new, key=lambda x: int(x[1:]))
    EXISTING_FILE.write_text("\n".join(all_qids), encoding="utf-8")
    print(f"\nUpdated {EXISTING_FILE} -> {len(all_qids)} total QIDs")

    # Write new-only file
    sorted_new = sorted(truly_new, key=lambda x: int(x[1:]))
    NEW_ONLY_FILE.write_text("\n".join(sorted_new), encoding="utf-8")
    print(f"Written  {NEW_ONLY_FILE} -> {len(sorted_new)} new QIDs")
    print(f"\nNext step: upload {NEW_ONLY_FILE.name} to server, run fetch_2hop_triples.py with this file as input.")


if __name__ == "__main__":
    main()