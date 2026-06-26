"""
compare_inspect.py

Compares two sets of re_inspect results (before and after cleaning).
Parses the TOP 10 SENTENCES section from each category's inspect txt,
and shows the change in triple counts per rank.

Usage:
  python compare_inspect.py \
      --before re_inspect_before_clean \
      --after re_inspect_after_1and3
"""

import argparse
import os
import re


CATEGORIES = [
    "album", "film", "human", "river", "mountain", "building",
    "business", "human_settlement", "literary_work", "chemical",
    "asteroid", "gene",
]


def parse_summary_stats(text):
    """Parse the augmentation summary block for basic stats."""
    stats = {}
    patterns = {
        "sentences": r"Sentences\s*:\s*(\d+)",
        "triples_total": r"Triples total\s*:\s*(\d+)",
        "triples_1hop": r"Triples 1-hop\s*:\s*(\d+)",
        "triples_2hop": r"Triples 2-hop\s*:\s*(\d+)",
    }
    for key, pattern in patterns.items():
        m = re.search(pattern, text)
        if m:
            stats[key] = int(m.group(1))
    return stats


def parse_top10(text):
    """
    Parse TOP 10 SENTENCES BY TOTAL TRIPLE COUNT block.
    Returns list of dicts: {rank, total, hop1, hop2, entity, sentence_id}
    """
    # Find the section
    section_match = re.search(
        r"TOP \d+ SENTENCES BY TOTAL TRIPLE COUNT(.*?)(?=\n\[|\Z)",
        text, re.DOTALL
    )
    if not section_match:
        return []

    section = section_match.group(1)
    entries = []

    # Each rank line looks like:
    # ── Rank 1 | 22 triples (17 1-hop, 5 2-hop) | entity: Q123_Foo | sentence_id: 1_0
    rank_pattern = re.compile(
        r"Rank\s+(\d+)\s*\|\s*(\d+)\s+triples?\s*\((\d+)\s+1-hop,\s*(\d+)\s+2-hop\)"
        r"\s*\|\s*entity:\s*(\S+)\s*\|\s*sentence_id:\s*(\S+)"
    )
    for m in rank_pattern.finditer(section):
        entries.append({
            "rank": int(m.group(1)),
            "total": int(m.group(2)),
            "hop1": int(m.group(3)),
            "hop2": int(m.group(4)),
            "entity": m.group(5),
            "sentence_id": m.group(6),
        })

    return entries


def load_inspect(folder, category):
    path = os.path.join(folder, f"{category}_inspect.txt")
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def fmt_change(before, after):
    diff = after - before
    sign = "+" if diff >= 0 else ""
    return f"{after} ({sign}{diff})"


def print_category_comparison(category, before_text, after_text, f_out):
    def out(line=""):
        print(line)
        f_out.write(line + "\n")

    out(f"\n{'#' * 70}")
    out(f"  CATEGORY: {category.upper()}")
    out(f"{'#' * 70}")

    # Summary stats
    b_stats = parse_summary_stats(before_text)
    a_stats = parse_summary_stats(after_text)

    out(f"\n  {'Metric':<25} {'Before':>10}  {'After (change)':>18}")
    out(f"  {'-' * 55}")
    for key, label in [
        ("sentences", "Sentences"),
        ("triples_total", "Triples total"),
        ("triples_1hop", "Triples 1-hop"),
        ("triples_2hop", "Triples 2-hop"),
    ]:
        bv = b_stats.get(key, 0)
        av = a_stats.get(key, 0)
        out(f"  {label:<25} {bv:>10}  {fmt_change(bv, av):>18}")

    # Top 10 comparison
    b_top = parse_top10(before_text)
    a_top = parse_top10(after_text)

    out(f"\n  TOP 10 SENTENCES BY TOTAL TRIPLE COUNT")
    out(f"  {'Rank':<6} {'Before':^28} {'After':^28} {'Change':>8}")
    out(f"  {'-' * 72}")

    max_rank = max(
        max((e["rank"] for e in b_top), default=0),
        max((e["rank"] for e in a_top), default=0),
    )

    b_by_rank = {e["rank"]: e for e in b_top}
    a_by_rank = {e["rank"]: e for e in a_top}

    for rank in range(1, max_rank + 1):
        b = b_by_rank.get(rank)
        a = a_by_rank.get(rank)

        if b:
            b_str = f"{b['total']} triples ({b['hop1']} 1h, {b['hop2']} 2h)"
        else:
            b_str = "-"

        if a:
            a_str = f"{a['total']} triples ({a['hop1']} 1h, {a['hop2']} 2h)"
        else:
            a_str = "-"

        if b and a:
            diff = a["total"] - b["total"]
            sign = "+" if diff >= 0 else ""
            change_str = f"{sign}{diff}"
        else:
            change_str = "-"

        out(f"  #{rank:<5} {b_str:<28} {a_str:<28} {change_str:>8}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--before", default="re_inspect_before_clean")
    parser.add_argument("--after", default="re_inspect_after_1and3")
    parser.add_argument("--categories", nargs="+", default=CATEGORIES)
    parser.add_argument("--output", default="inspect_comparison.txt")
    args = parser.parse_args()

    with open(args.output, "w", encoding="utf-8") as f_out:
        f_out.write(f"Inspect comparison: {args.before}  vs  {args.after}\n")

        for category in args.categories:
            before_text = load_inspect(args.before, category)
            after_text = load_inspect(args.after, category)

            if before_text is None:
                print(f"[SKIP] {category}: before file not found")
                continue
            if after_text is None:
                print(f"[SKIP] {category}: after file not found")
                continue

            print_category_comparison(category, before_text, after_text, f_out)

    print(f"\nComparison written to: {args.output}")


if __name__ == "__main__":
    main()