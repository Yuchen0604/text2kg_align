"""
dryrun_cleaning_stats.py

Dry-run statistics for three cleaning operations on re_data/{category}.jsonl.
Each operation is evaluated independently against the original data.

Operations:
  Op1: Self-reference filter
       Delete triples where predicate is 'product or material produced' or 'country'
       AND subject_label == object_label.
  Op2: Ontology predicate filter
       Delete all triples where predicate_id is P31 (instance of) or P279 (subclass of).
       Drop sentence if it ends up with 0 triples.
  Op3: Label-level dedup
       Within each sentence, keep only the first triple with a given
       (subject_label, predicate_label, object_label). Drop sentence if 0 triples remain.

Usage:
  python dryrun_cleaning_stats.py --re_data_dir re_data
  python dryrun_cleaning_stats.py --re_data_dir re_data --categories literary_work film
"""

import argparse
import json
import os
from collections import defaultdict


CATEGORIES = [
    "album", "film", "human", "river", "mountain", "building",
    "business", "human_settlement", "literary_work", "chemical",
    "asteroid", "gene",
]

SELFREF_PREDICATES = {"product or material produced", "country"}
ONTOLOGY_PREDICATE_IDS = {"P31", "P279"}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def load_records(filepath):
    records = []
    with open(filepath, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def triple_counts(records):
    """Return aggregate counts from a list of sentence records."""
    n_sentences = len(records)
    n_triples = sum(len(r["triples"]) for r in records)
    n_1hop = sum(
        sum(1 for t in r["triples"] if t.get("hop") == 1) for r in records
    )
    n_2hop = sum(
        sum(1 for t in r["triples"] if t.get("hop") == 2) for r in records
    )
    return n_sentences, n_triples, n_1hop, n_2hop


def triple_dist(records):
    """Return distribution dict: count -> number of sentences with that many triples."""
    dist = defaultdict(int)
    for r in records:
        dist[len(r["triples"])] += 1
    return dist


def top_triple_counts(records, n=3):
    counts = sorted([len(r["triples"]) for r in records], reverse=True)
    return counts[:n]


def pct_over_threshold(records, threshold=20):
    over = sum(1 for r in records if len(r["triples"]) > threshold)
    total = len(records)
    return 100 * over / total if total else 0


# ---------------------------------------------------------------------------
# Operations
# ---------------------------------------------------------------------------

def apply_op1(records):
    """Self-reference filter for specific predicates."""
    result = []
    removed_triples = 0
    for r in records:
        kept = []
        for t in r["triples"]:
            if (
                t.get("predicate_label") in SELFREF_PREDICATES
                and t.get("subject_label") == t.get("object_label")
            ):
                removed_triples += 1
            else:
                kept.append(t)
        # Op1 keeps sentence even if 0 triples remain (per spec: only Op2/Op3 drop)
        new_r = dict(r)
        new_r["triples"] = kept
        result.append(new_r)
    return result, removed_triples


def apply_op2(records):
    """Ontology predicate filter (P31, P279). Drop sentence if 0 triples remain."""
    result = []
    removed_triples = 0
    dropped_sentences = 0
    for r in records:
        kept = []
        for t in r["triples"]:
            if t.get("predicate_id") in ONTOLOGY_PREDICATE_IDS:
                removed_triples += 1
            else:
                kept.append(t)
        if len(kept) == 0:
            dropped_sentences += 1
        else:
            new_r = dict(r)
            new_r["triples"] = kept
            result.append(new_r)
    return result, removed_triples, dropped_sentences


def apply_op3(records):
    """Label-level dedup within sentence. Drop sentence if 0 triples remain."""
    result = []
    removed_triples = 0
    dropped_sentences = 0
    for r in records:
        seen = set()
        kept = []
        for t in r["triples"]:
            key = (
                t.get("subject_label", ""),
                t.get("predicate_label", ""),
                t.get("object_label", ""),
            )
            if key in seen:
                removed_triples += 1
            else:
                seen.add(key)
                kept.append(t)
        if len(kept) == 0:
            dropped_sentences += 1
        else:
            new_r = dict(r)
            new_r["triples"] = kept
            result.append(new_r)
    return result, removed_triples, dropped_sentences


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------

def bar(pct, width=20):
    filled = int(round(pct / 100 * width))
    return "#" * filled


def fmt_dist(dist, total_sentences):
    lines = []
    max_count = max(dist.keys()) if dist else 0
    for k in range(1, min(max_count, 4) + 1):
        n = dist.get(k, 0)
        p = 100 * n / total_sentences if total_sentences else 0
        lines.append(f"  {k} triple(s): {n:>7}  ({p:5.1f}%)  {bar(p)}")
    # 5+
    n5 = sum(v for k, v in dist.items() if k >= 5)
    p5 = 100 * n5 / total_sentences if total_sentences else 0
    lines.append(f"  5+ triple(s): {n5:>6}  ({p5:5.1f}%)  {bar(p5)}")
    return "\n".join(lines)


def fmt_change(before, after, pct=False):
    diff = after - before
    sign = "+" if diff >= 0 else ""
    if pct:
        return f"{after:.2f}  ({sign}{diff:.2f})"
    return f"{after}  ({sign}{diff})"


def print_op_stats(op_name, op_desc, original, after,
                   removed_triples, dropped_sentences=0):
    orig_s, orig_t, orig_1h, orig_2h = triple_counts(original)
    aft_s, aft_t, aft_1h, aft_2h = triple_counts(after)
    orig_avg = orig_t / orig_s if orig_s else 0
    aft_avg = aft_t / aft_s if aft_s else 0

    orig_dist = triple_dist(original)
    aft_dist = triple_dist(after)

    orig_top = top_triple_counts(original)
    aft_top = top_triple_counts(after)

    orig_pct20 = pct_over_threshold(original, 20)
    aft_pct20 = pct_over_threshold(after, 20)

    print(f"\n{'=' * 70}")
    print(f"  {op_name}: {op_desc}")
    print(f"{'=' * 70}")
    print(f"  Triples removed          : {removed_triples}")
    if dropped_sentences:
        print(f"  Sentences dropped        : {dropped_sentences}")
    print()
    print(f"  {'Metric':<35} {'Before':>10}  {'After (change)':>20}")
    print(f"  {'-' * 67}")
    print(f"  {'Sentences':<35} {orig_s:>10}  {fmt_change(orig_s, aft_s):>20}")
    print(f"  {'Triples total':<35} {orig_t:>10}  {fmt_change(orig_t, aft_t):>20}")
    print(f"  {'Triples 1-hop':<35} {orig_1h:>10}  {fmt_change(orig_1h, aft_1h):>20}")
    print(f"  {'Triples 2-hop':<35} {orig_2h:>10}  {fmt_change(orig_2h, aft_2h):>20}")
    print(f"  {'Avg triples/sentence':<35} {orig_avg:>10.2f}  {fmt_change(orig_avg, aft_avg, pct=True):>20}")
    print()
    print(f"  [ TRIPLE COUNT DISTRIBUTION ] Before -> After")
    print(f"  {'--- Before ---'}")
    print(fmt_dist(orig_dist, orig_s))
    print(f"  {'--- After ---'}")
    print(fmt_dist(aft_dist, aft_s))
    print()
    print(f"  Top 3 sentences by triple count:")
    print(f"    Before: {orig_top}")
    print(f"    After:  {aft_top}")
    print()
    print(f"  % sentences with >20 triples:")
    print(f"    Before: {orig_pct20:.1f}%  ->  After: {aft_pct20:.1f}%")


def print_category_header(category):
    print(f"\n{'#' * 70}")
    print(f"  CATEGORY: {category.upper()}")
    print(f"{'#' * 70}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--re_data_dir", default="re_data")
    parser.add_argument("--categories", nargs="+", default=CATEGORIES)
    parser.add_argument("--output", default="dry_run_results.txt")
    args = parser.parse_args()

    import sys

    class Tee:
        def __init__(self, *streams):
            self.streams = streams
        def write(self, data):
            for s in self.streams:
                s.write(data)
        def flush(self):
            for s in self.streams:
                s.flush()

    f_out = open(args.output, "w", encoding="utf-8")
    sys.stdout = Tee(sys.__stdout__, f_out)

    for category in args.categories:
        filepath = os.path.join(args.re_data_dir, f"{category}.jsonl")
        if not os.path.exists(filepath):
            print(f"[SKIP] {filepath} not found")
            continue

        print_category_header(category)
        original = load_records(filepath)

        after_op1, rm1 = apply_op1(original)
        print_op_stats(
            "Op1", "Self-reference filter (country / product or material produced)",
            original, after_op1, rm1, dropped_sentences=0
        )

        after_op2, rm2, drop2 = apply_op2(original)
        print_op_stats(
            "Op2", "Ontology predicate filter (instance of P31 / subclass of P279)",
            original, after_op2, rm2, dropped_sentences=drop2
        )

        after_op3, rm3, drop3 = apply_op3(original)
        print_op_stats(
            "Op3", "Label-level dedup (keep first triple per unique label combo)",
            original, after_op3, rm3, dropped_sentences=drop3
        )

    f_out.close()
    sys.stdout = sys.__stdout__
    print(f"Results saved to {args.output}")


if __name__ == "__main__":
    main()