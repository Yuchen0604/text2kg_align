"""
scan_re_data_stats.py

Scans all category jsonl files in re_data as one unified dataset.
Outputs overall statistics to a log file.

Statistics:
  - Total sentences
  - Total unique entities (by entity field)
  - Total triples
  - Total unique relations (by predicate_id)

Usage:
  python scan_re_data_stats.py --re_data_dir re_data
  python scan_re_data_stats.py --re_data_dir re_data --output re_data_stats.txt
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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--re_data_dir", default="re_data")
    parser.add_argument("--output", default="re_data_stats.txt")
    parser.add_argument("--categories", nargs="+", default=CATEGORIES)
    args = parser.parse_args()

    total_sentences = 0
    total_triples = 0
    unique_entities = set()
    unique_predicates = set()  # (predicate_id, predicate_label)

    category_stats = []

    for category in args.categories:
        filepath = os.path.join(args.re_data_dir, f"{category}.jsonl")
        if not os.path.exists(filepath):
            print(f"  [SKIP] {filepath} not found")
            continue

        cat_sentences = 0
        cat_triples = 0
        cat_entities = set()
        cat_predicates = set()

        with open(filepath, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                record = json.loads(line)
                cat_sentences += 1
                cat_entities.add(record.get("entity", ""))
                for triple in record.get("triples", []):
                    cat_triples += 1
                    pid = triple.get("predicate_id", "")
                    plabel = triple.get("predicate_label", "")
                    cat_predicates.add((pid, plabel))
                    unique_predicates.add((pid, plabel))

        unique_entities.update(cat_entities)
        total_sentences += cat_sentences
        total_triples += cat_triples

        category_stats.append({
            "category": category,
            "sentences": cat_sentences,
            "entities": len(cat_entities),
            "triples": cat_triples,
            "unique_relations": len(cat_predicates),
        })

    lines = []
    lines.append("=" * 60)
    lines.append("RE DATA STATISTICS (all categories combined)")
    lines.append("=" * 60)
    lines.append(f"  Total sentences        : {total_sentences}")
    lines.append(f"  Total unique entities  : {len(unique_entities)}")
    lines.append(f"  Total triples          : {total_triples}")
    lines.append(f"  Total unique relations : {len(unique_predicates)}")
    lines.append("")
    lines.append("[ PER CATEGORY ]")
    lines.append(f"  {'Category':<22} {'Sentences':>10} {'Entities':>9} {'Triples':>8} {'Relations':>10}")
    lines.append(f"  {'-' * 62}")
    for s in category_stats:
        lines.append(
            f"  {s['category']:<22} {s['sentences']:>10} {s['entities']:>9} "
            f"{s['triples']:>8} {s['unique_relations']:>10}"
        )

    output = "\n".join(lines)
    print(output)

    with open(args.output, "w", encoding="utf-8") as f:
        f.write(output + "\n")
    print(f"\nStats written to: {args.output}")


if __name__ == "__main__":
    main()