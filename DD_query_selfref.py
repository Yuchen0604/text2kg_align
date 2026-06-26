"""
query_selfref.py

Query selfref_audit.jsonl by predicate label, print readable examples.

Usage:
  python query_selfref.py --predicate "product or material produced" --n 5
  python query_selfref.py --predicate "country" --n 10 --category film
  python query_selfref.py --list   # list all predicates and their counts
"""

import argparse
import json
import os
from collections import defaultdict


def load_records(audit_path):
    records = []
    with open(audit_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def list_predicates(records):
    counts = defaultdict(int)
    for r in records:
        counts[r["predicate_label"]] += 1
    print(f"\n{'Predicate':<45} {'Count':>6}")
    print("-" * 53)
    for pred, cnt in sorted(counts.items(), key=lambda x: -x[1]):
        print(f"{pred:<45} {cnt:>6}")


def print_examples(records, predicate, n, category=None):
    filtered = [
        r for r in records
        if r["predicate_label"] == predicate
        and (category is None or r["category"] == category)
    ]

    if not filtered:
        print(f"No records found for predicate '{predicate}'"
              + (f" in category '{category}'" if category else "") + ".")
        return

    print(f"\nFound {len(filtered)} records for predicate '{predicate}'"
          + (f" in category '{category}'" if category else "")
          + f". Showing up to {n}.\n")
    print("=" * 80)

    for i, r in enumerate(filtered[:n]):
        print(f"[{i+1}] Category: {r['category']}  |  Entity: {r['entity']}"
              f"  |  Sentence ID: {r['sentence_id']}  |  Hop: {r['hop']}")
        print(f"Sentence:\n  {r['sentence']}")
        print(f"Triple:")
        print(f"  subject:   {r['subject_label']}  ({r['subject_id']})")
        print(f"  predicate: {r['predicate_label']}")
        print(f"  object:    {r['object_label']}  ({r['object_id']})")
        print("-" * 80)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--audit", default="scan_output/selfref_audit.jsonl",
        help="Path to selfref_audit.jsonl"
    )
    parser.add_argument(
        "--predicate", default=None,
        help="Predicate label to query"
    )
    parser.add_argument(
        "--n", type=int, default=5,
        help="Number of examples to show"
    )
    parser.add_argument(
        "--category", default=None,
        help="Filter by category (optional)"
    )
    parser.add_argument(
        "--list", action="store_true",
        help="List all predicates and their counts"
    )
    args = parser.parse_args()

    if not os.path.exists(args.audit):
        print(f"Audit file not found: {args.audit}")
        return

    records = load_records(args.audit)
    print(f"Loaded {len(records)} self-reference records.")

    if args.list:
        list_predicates(records)
    elif args.predicate:
        print_examples(records, args.predicate, args.n, args.category)
    else:
        print("Specify --predicate <name> or --list.")


if __name__ == "__main__":
    main()