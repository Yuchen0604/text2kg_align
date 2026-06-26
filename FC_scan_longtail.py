"""
scan_merged_distribution.py

Merges all re_data/{category}.jsonl files into one virtual dataset
and computes the triple count distribution across all sentences.

Outputs percentiles, distribution table, and the p99 cutoff threshold.

Usage:
  python scan_merged_distribution.py --re_data_dir re_data
"""

import argparse
import json
import os
import statistics


CATEGORIES = [
    "album", "film", "human", "river", "mountain", "building",
    "business", "human_settlement", "literary_work", "chemical",
    "asteroid", "gene",
]


def percentile(data, p):
    """Compute p-th percentile (0-100) of a sorted list."""
    if not data:
        return 0
    k = (len(data) - 1) * p / 100
    f = int(k)
    c = f + 1
    if c >= len(data):
        return data[f]
    return data[f] + (data[c] - data[f]) * (k - f)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--re_data_dir", default="re_data")
    parser.add_argument("--output", default="merged_distribution.txt")
    parser.add_argument("--categories", nargs="+", default=CATEGORIES)
    args = parser.parse_args()

    triple_counts = []

    for category in args.categories:
        filepath = os.path.join(args.re_data_dir, f"{category}.jsonl")
        if not os.path.exists(filepath):
            print(f"  [SKIP] {filepath} not found")
            continue
        with open(filepath, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                record = json.loads(line)
                triple_counts.append(len(record.get("triples", [])))

    triple_counts.sort()
    total = len(triple_counts)

    # Percentiles
    p50  = percentile(triple_counts, 50)
    p75  = percentile(triple_counts, 75)
    p90  = percentile(triple_counts, 90)
    p95  = percentile(triple_counts, 95)
    p99  = percentile(triple_counts, 99)
    pmax = triple_counts[-1] if triple_counts else 0
    avg  = sum(triple_counts) / total if total else 0

    # p99 cutoff: sentences with triple count > p99 would be removed
    p99_int = int(p99)
    sentences_over_p99 = sum(1 for c in triple_counts if c > p99_int)

    # Distribution table (1, 2, 3, 4, 5+)
    from collections import defaultdict
    dist = defaultdict(int)
    for c in triple_counts:
        dist[c] += 1

    lines = []
    lines.append("=" * 60)
    lines.append("MERGED TRIPLE COUNT DISTRIBUTION (all categories)")
    lines.append("=" * 60)
    lines.append(f"  Total sentences : {total}")
    lines.append(f"  Avg triples/sent: {avg:.2f}")
    lines.append("")
    lines.append("[ PERCENTILES ]")
    lines.append(f"  p50  = {p50:.0f}")
    lines.append(f"  p75  = {p75:.0f}")
    lines.append(f"  p90  = {p90:.0f}")
    lines.append(f"  p95  = {p95:.0f}")
    lines.append(f"  p99  = {p99:.0f}")
    lines.append(f"  max  = {pmax}")
    lines.append("")
    lines.append(f"[ P99 CUTOFF IMPACT ]")
    lines.append(f"  Cutoff threshold (> {p99_int} triples)")
    lines.append(f"  Sentences removed: {sentences_over_p99} ({100*sentences_over_p99/total:.2f}%)")
    lines.append(f"  Sentences kept   : {total - sentences_over_p99} ({100*(total-sentences_over_p99)/total:.2f}%)")
    lines.append("")
    lines.append("[ TRIPLE COUNT DISTRIBUTION ]")

    def bar(pct, width=20):
        return "#" * int(round(pct / 100 * width))

    max_count = max(dist.keys()) if dist else 0
    for k in range(1, min(max_count, 9) + 1):
        n = dist.get(k, 0)
        p = 100 * n / total if total else 0
        lines.append(f"  {k:>2} triple(s): {n:>7}  ({p:5.1f}%)  {bar(p)}")
    n10 = sum(v for k, v in dist.items() if k >= 10)
    p10 = 100 * n10 / total if total else 0
    lines.append(f"  10+ triple(s): {n10:>5}  ({p10:5.1f}%)  {bar(p10)}")

    output = "\n".join(lines)
    print(output)

    with open(args.output, "w", encoding="utf-8") as f:
        f.write(output + "\n")
    print(f"\nWritten to: {args.output}")


if __name__ == "__main__":
    main()