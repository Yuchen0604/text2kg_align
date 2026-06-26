"""
extract_top10.py

For each category, extracts the top N sentences by total triple count
from re_data/{category}.jsonl and prints full sentence text and all triples.

Output: top10_output/{category}_top10.txt

Usage:
  python extract_top10.py --re_data_dir re_data
  python extract_top10.py --re_data_dir re_data --n 10 --categories literary_work film
"""

import argparse
import json
import os


CATEGORIES = [
    "album", "film", "human", "river", "mountain", "building",
    "business", "human_settlement", "literary_work", "chemical",
    "asteroid", "gene",
]


def extract_top_n(category, re_data_dir, n):
    filepath = os.path.join(re_data_dir, f"{category}.jsonl")
    if not os.path.exists(filepath):
        return None

    records = []
    with open(filepath, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            record = json.loads(line)
            records.append(record)

    records.sort(key=lambda r: len(r.get("triples", [])), reverse=True)
    return records[:n]


def format_record(rank, record):
    triples = record.get("triples", [])
    n_total = len(triples)
    n_1hop = sum(1 for t in triples if t.get("hop") == 1)
    n_2hop = sum(1 for t in triples if t.get("hop") == 2)

    lines = []
    lines.append(f"{'─' * 70}")
    lines.append(
        f"Rank {rank}  |  {n_total} triples ({n_1hop} 1-hop, {n_2hop} 2-hop)"
        f"  |  entity: {record.get('entity', '')}"
        f"  |  sentence_id: {record.get('sentence_id', '')}"
    )
    lines.append("")
    lines.append("Sentence:")
    lines.append(f"  {record.get('sentence', '')}")
    lines.append("")
    lines.append("Triples:")

    for t in triples:
        hop = t.get("hop", "?")
        s = t.get("subject_label", "")
        p = t.get("predicate_label", "")
        o = t.get("object_label", "")
        s_id = t.get("subject_id", "")
        p_id = t.get("predicate_id", "")
        o_id = t.get("object_id", "")
        lines.append(f"  [{hop}hop] ({p_id}) {p}")
        lines.append(f"         {s} ({s_id})  ->  {o} ({o_id})")

    return "\n".join(lines)


def process_category(category, re_data_dir, output_dir, n):
    top = extract_top_n(category, re_data_dir, n)
    if top is None:
        print(f"  [SKIP] {category}: file not found")
        return

    lines = []
    lines.append(f"{'=' * 70}")
    lines.append(f"  CATEGORY: {category.upper()}  --  TOP {n} SENTENCES BY TRIPLE COUNT")
    lines.append(f"{'=' * 70}")

    for rank, record in enumerate(top, start=1):
        lines.append(format_record(rank, record))

    content = "\n".join(lines) + "\n"

    out_path = os.path.join(output_dir, f"{category}_top{n}.txt")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(content)

    top_count = len(top[0].get("triples", [])) if top else 0
    print(f"  {category}: top sentence has {top_count} triples -> {out_path}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--re_data_dir", default="re_data")
    parser.add_argument("--output_dir", default="top10_output")
    parser.add_argument("--n", type=int, default=10)
    parser.add_argument("--categories", nargs="+", default=CATEGORIES)
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)
    print(f"=== Extracting top {args.n} sentences per category ===")

    for category in args.categories:
        process_category(category, args.re_data_dir, args.output_dir, args.n)

    print(f"\nDone. Output written to: {args.output_dir}/")


if __name__ == "__main__":
    main()