"""
merge_re_data.py

Merges all re_data/{category}.jsonl files into a single jsonl.
Removes hop information from all triples.
Produces two output versions:
  1. Full: all sentences combined
  2. Truncated: sentences with triple count above the specified percentile removed

Usage:
  python merge_re_data.py --re_data_dir re_data
  python merge_re_data.py --re_data_dir re_data --percentile 0.99
  python merge_re_data.py --re_data_dir re_data \
      --output_full wiki_s2t_full.jsonl \
      --output_truncated wiki_s2t_p99.jsonl
"""

import argparse
import json
import os


CATEGORIES = [
    "album", "film", "human", "river", "mountain", "building",
    "business", "human_settlement", "literary_work", "chemical",
    "asteroid", "gene",
]

TRIPLE_FIELDS_TO_KEEP = [
    "subject_id", "subject_label",
    "predicate_id", "predicate_label",
    "object_id", "object_label",
]


def strip_hop(triple):
    """Return a new triple dict with hop field removed."""
    return {k: triple[k] for k in TRIPLE_FIELDS_TO_KEEP if k in triple}


def compute_percentile(values, p):
    """Compute p-th percentile (0.0-1.0) of a sorted list."""
    if not values:
        return 0
    k = (len(values) - 1) * p
    f = int(k)
    c = f + 1
    if c >= len(values):
        return values[f]
    return values[f] + (values[c] - values[f]) * (k - f)


def load_all_records(re_data_dir, categories):
    records = []
    for category in categories:
        filepath = os.path.join(re_data_dir, f"{category}.jsonl")
        if not os.path.exists(filepath):
            print(f"  [SKIP] {filepath} not found")
            continue
        with open(filepath, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                record = json.loads(line)
                # Strip hop from all triples
                record["triples"] = [strip_hop(t) for t in record.get("triples", [])]
                records.append(record)
    return records


def write_jsonl(records, output_path):
    with open(output_path, "w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--re_data_dir", default="re_data")
    parser.add_argument("--categories", nargs="+", default=CATEGORIES)
    parser.add_argument(
        "--percentile", type=float, default=0.99,
        help="Percentile cutoff for truncated version (default: 0.99). "
             "Sentences with triple count strictly above this percentile are removed."
    )
    parser.add_argument("--output_full", default="wiki_s2t_full.jsonl")
    parser.add_argument("--output_truncated", default="wiki_s2t_p99.jsonl")
    args = parser.parse_args()

    print(f"Loading records from {args.re_data_dir}...")
    records = load_all_records(args.re_data_dir, args.categories)
    total = len(records)
    print(f"  Loaded {total} sentences.")

    # Compute percentile threshold
    triple_counts = sorted(len(r["triples"]) for r in records)
    threshold = compute_percentile(triple_counts, args.percentile)
    threshold_int = int(threshold)

    print(f"\nPercentile p{args.percentile*100:.0f} = {threshold:.1f} "
          f"-> cutoff threshold: > {threshold_int} triples")

    # Version 1: full
    print(f"\nWriting full version -> {args.output_full}")
    write_jsonl(records, args.output_full)
    print(f"  {total} sentences written.")

    # Version 2: truncated
    truncated = [r for r in records if len(r["triples"]) <= threshold_int]
    removed = total - len(truncated)
    print(f"\nWriting truncated version -> {args.output_truncated}")
    write_jsonl(truncated, args.output_truncated)
    print(f"  {len(truncated)} sentences written, {removed} removed "
          f"({100*removed/total:.2f}%).")

    # Summary
    print(f"\n{'=' * 50}")
    print(f"SUMMARY")
    print(f"{'=' * 50}")
    print(f"  Percentile cutoff  : p{args.percentile*100:.0f} = {threshold:.1f} "
          f"(threshold > {threshold_int})")
    print(f"  Full version       : {total} sentences -> {args.output_full}")
    print(f"  Truncated version  : {len(truncated)} sentences -> {args.output_truncated}")
    print(f"  Removed            : {removed} sentences ({100*removed/total:.2f}%)")


if __name__ == "__main__":
    main()