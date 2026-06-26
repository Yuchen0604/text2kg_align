"""
Quick script to count how many unique 2-hop predicates are missing from the CSV.
"""
import csv
import json
from pathlib import Path

INPUT_DIR = Path(r"C:\Users\yuche\Desktop\Wiki-S2T\ts_data_2hop")
CSV_PATH  = INPUT_DIR / "predicate_descriptions.csv"

# Load existing predicates
existing = set()
with open(CSV_PATH, encoding="utf-8", newline="") as f:
    for row in csv.DictReader(f):
        pid = row.get("predicate_id", "").strip()
        if pid:
            existing.add(pid)
print(f"Predicates in CSV : {len(existing)}")

# Scan 2-hop predicates
all_2hop_pids = set()
for filepath in INPUT_DIR.rglob("*.json"):
    try:
        with open(filepath, encoding="utf-8") as f:
            data = json.load(f)
        for record in data:
            for triple in record.get("triples_2hop", []):
                pid = triple.get("predicate_id", "").strip()
                if pid:
                    all_2hop_pids.add(pid)
    except Exception:
        continue

missing = all_2hop_pids - existing
print(f"Unique 2-hop predicates   : {len(all_2hop_pids)}")
print(f"Already in CSV            : {len(all_2hop_pids & existing)}")
print(f"Missing (need API query)  : {len(missing)}")
print(f"Estimated time at 60s/req : {len(missing) // 60}h {len(missing) % 60}m")