"""
clean_op_instance_of.py

Removes all triples where predicate_id is P31 (instance of),
regardless of hop or any other condition.
Drops sentence if it ends up with 0 triples after cleaning.

Overwrites re_data/{category}.jsonl in place.
Logs removed triples to clean_logs/op_instance_of/{category}.jsonl.
Writes summary to clean_logs/op_instance_of/summary.txt.

Usage:
  python clean_op_instance_of.py --re_data_dir re_data
  python clean_op_instance_of.py --re_data_dir re_data --categories film album
"""

import argparse
import json
import os


CATEGORIES = [
    "album", "film", "human", "river", "mountain", "building",
    "business", "human_settlement", "literary_work", "chemical",
    "asteroid", "gene",
]

INSTANCE_OF_PREDICATE_ID = "P31"


def process_category(category, re_data_dir, log_dir):
    filepath = os.path.join(re_data_dir, f"{category}.jsonl")
    if not os.path.exists(filepath):
        return None

    log_path = os.path.join(log_dir, f"{category}.jsonl")

    records_out = []
    total_removed = 0
    total_dropped_sentences = 0

    with open(filepath, "r", encoding="utf-8") as f_in, \
         open(log_path, "w", encoding="utf-8") as f_log:

        for line in f_in:
            line = line.strip()
            if not line:
                continue
            record = json.loads(line)
            kept = []

            for triple in record.get("triples", []):
                if triple.get("predicate_id") == INSTANCE_OF_PREDICATE_ID:
                    total_removed += 1
                    log_entry = {
                        "category": category,
                        "entity": record["entity"],
                        "sentence_id": record["sentence_id"],
                        "sentence": record["sentence"],
                        "removed_triple": triple,
                        "reason": "instance_of_P31",
                    }
                    f_log.write(json.dumps(log_entry, ensure_ascii=False) + "\n")
                else:
                    kept.append(triple)

            if len(kept) == 0:
                total_dropped_sentences += 1
                log_entry = {
                    "category": category,
                    "entity": record["entity"],
                    "sentence_id": record["sentence_id"],
                    "sentence": record["sentence"],
                    "removed_triple": None,
                    "reason": "sentence_dropped_zero_triples",
                }
                f_log.write(json.dumps(log_entry, ensure_ascii=False) + "\n")
                continue

            new_record = dict(record)
            new_record["triples"] = kept
            records_out.append(new_record)

    with open(filepath, "w", encoding="utf-8") as f_out:
        for record in records_out:
            f_out.write(json.dumps(record, ensure_ascii=False) + "\n")

    return total_removed, total_dropped_sentences


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--re_data_dir", default="re_data")
    parser.add_argument("--log_dir", default="clean_logs/op_instance_of")
    parser.add_argument("--categories", nargs="+", default=CATEGORIES)
    args = parser.parse_args()

    os.makedirs(args.log_dir, exist_ok=True)
    summary_path = os.path.join(args.log_dir, "summary.txt")

    lines = []
    lines.append("=== Op instance_of: instance of (P31) filter ===")

    total_removed = 0
    total_dropped = 0

    for category in args.categories:
        result = process_category(category, args.re_data_dir, args.log_dir)
        if result is None:
            line = f"  {category}: [SKIP] file not found"
        else:
            removed, dropped = result
            total_removed += removed
            total_dropped += dropped
            line = f"  {category}: removed {removed} triples"
            if dropped:
                line += f", dropped {dropped} sentences"
        lines.append(line)

    lines.append(f"\nTotal triples removed: {total_removed}")
    lines.append(f"Total sentences dropped: {total_dropped}")
    lines.append(f"Logs written to: {args.log_dir}/")

    summary = "\n".join(lines)
    print(summary)

    with open(summary_path, "w", encoding="utf-8") as f:
        f.write(summary + "\n")

    print(f"Summary written to: {summary_path}")


if __name__ == "__main__":
    main()