"""
compute_category_statistics.py

Reads the three aggregated CSV files for each category from:
    ts_data/STATISTICS/

Computes totals and averages, then writes a single summary CSV to:
    ts_data/cat_statistics_agg/category_statistics.csv

Each row = one category.
"""

import os
import pandas as pd

# ── Configuration ─────────────────────────────────────────────────────────────

ROOT       = r"C:\Users\yuche\Desktop\Wiki-S2T"
INPUT_DIR  = os.path.join(ROOT, "ts_data", "STATISTICS")
OUTPUT_DIR = os.path.join(ROOT, "ts_data", "cat_statistics_agg")

CATEGORIES = [
    "album", "building", "business", "film", "human", "human_settlement",
    "literary_work", "river", "asteroid", "chemical", "gene", "mountain",
]

# ── Helpers ───────────────────────────────────────────────────────────────────

def avg(total, count, decimals=2):
    if count == 0:
        return None
    return round(total / count, decimals)


def process_triple_statistics(path: str) -> dict:
    df = pd.read_csv(path)
    n = len(df)
    total_triples   = int(df["triples_after_filter"].sum())
    total_preds     = int(df["predicates_after_filter"].sum())
    return {
        "triple_entity_count":              n,
        "triples_after_filter_total":       total_triples,
        "triples_after_filter_avg":         avg(total_triples, n),
        "predicates_after_filter_total":    total_preds,
        "predicates_after_filter_avg":      avg(total_preds, n),
    }


def process_sentence_stats(path: str) -> dict:
    df = pd.read_csv(path)
    n = len(df)
    total_kept = int(df["kept"].sum())
    return {
        "sentence_entity_count":   n,
        "sentences_kept_total":    total_kept,
        "sentences_kept_avg":      avg(total_kept, n),
    }


def process_match_stats(path: str) -> dict:
    df = pd.read_csv(path)
    n = len(df)

    col_match  = "triples with at least one match"
    col_zero   = "triples with zero matches"
    col_ten    = "triples with more than ten matches"

    total_match = int(df[col_match].sum())
    total_zero  = int(df[col_zero].sum())
    total_ten   = int(df[col_ten].sum())

    entities_with_match = int((df[col_match] > 0).sum())
    entities_zero_match = int((df[col_zero] == df["total triples"]).sum())

    return {
        "match_entity_count":                   n,
        "triples_with_match_total":             total_match,
        "triples_with_match_avg":               avg(total_match, n),
        "triples_zero_match_total":             total_zero,
        "triples_zero_match_avg":               avg(total_zero, n),
        "triples_more_than_ten_matches_total":  total_ten,
        "triples_more_than_ten_matches_avg":    avg(total_ten, n),
        "entities_with_at_least_one_match":     entities_with_match,
        "entities_with_zero_matches":           entities_zero_match,
    }


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    rows = []

    for category in CATEGORIES:
        print(f"Processing {category} ...")
        row = {"category": category}

        # triple_statistics
        triple_path = os.path.join(INPUT_DIR, f"{category}_triple_statistics.csv")
        if os.path.isfile(triple_path):
            row.update(process_triple_statistics(triple_path))
        else:
            print(f"  [WARN] Missing: {triple_path}")

        # sentence_stats
        sentence_path = os.path.join(INPUT_DIR, f"{category}_sentence_stats.csv")
        if os.path.isfile(sentence_path):
            row.update(process_sentence_stats(sentence_path))
        else:
            print(f"  [WARN] Missing: {sentence_path}")

        # match_stats
        match_path = os.path.join(INPUT_DIR, f"{category}_match_stats.csv")
        if os.path.isfile(match_path):
            row.update(process_match_stats(match_path))
        else:
            print(f"  [WARN] Missing: {match_path}")

        rows.append(row)

    out_df = pd.DataFrame(rows, columns=[
        "category",
        "triple_entity_count",
        "triples_after_filter_total",
        "triples_after_filter_avg",
        "predicates_after_filter_total",
        "predicates_after_filter_avg",
        "sentence_entity_count",
        "sentences_kept_total",
        "sentences_kept_avg",
        "match_entity_count",
        "triples_with_match_total",
        "triples_with_match_avg",
        "triples_zero_match_total",
        "triples_zero_match_avg",
        "triples_more_than_ten_matches_total",
        "triples_more_than_ten_matches_avg",
        "entities_with_at_least_one_match",
        "entities_with_zero_matches",
    ])

    out_path = os.path.join(OUTPUT_DIR, "category_statistics.csv")
    out_df.to_csv(out_path, index=False)
    print(f"\nDone. Output written to: {out_path}")


if __name__ == "__main__":
    main()