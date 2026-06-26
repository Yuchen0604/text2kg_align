"""
aggregate_statistics.py

Aggregates triple_statistics.csv, sentence_stats.csv, and match_stats.csv
across all rounds and parts for each category.

Usage:
    python aggregate_statistics.py

Output:
    For each category, three merged CSVs are written to:
    <root>/ts_data/<category>/<category>_triple_statistics.csv
    <root>/ts_data/<category>/<category>_sentence_stats.csv
    <root>/ts_data/<category>/<category>_match_stats.csv

    A summary report is also written to:
    <root>/ts_data/aggregation_summary.txt
"""

import os
import glob
import pandas as pd
from collections import defaultdict

# ── Configuration ────────────────────────────────────────────────────────────

ROOT = r"C:\Users\yuche\Desktop\Wiki-S2T"
TS_DATA = os.path.join(ROOT, "ts_data")

# The three CSV filenames inside every statistics/ folder
CSV_FILES = [
    "triple_statistics.csv",
    "sentence_stats.csv",
    "match_stats.csv",
]

# ── Helpers ──────────────────────────────────────────────────────────────────

def find_categories(ts_data_dir: str) -> list[str]:
    """
    Detect category names by finding all top-level dirs that contain at least
    one round folder (pattern: <category>_round_<n>).
    Returns a sorted, deduplicated list of category names.
    """
    categories = set()
    for entry in os.scandir(ts_data_dir):
        if not entry.is_dir():
            continue
        # Round folders look like: album_round_1, human_round_2, ...
        name = entry.name
        if "_round_" in name:
            category = name.split("_round_")[0]
            categories.add(category)
    return sorted(categories)


def find_statistics_dirs(ts_data_dir: str, category: str) -> list[str]:
    """
    Return all statistics/ directories belonging to a category, across all
    rounds and all parts.

    Pattern:
        ts_data/<category>_round_<n>/<category>_round_<n>_<m>_part_<k>/statistics/
    """
    pattern = os.path.join(
        ts_data_dir,
        f"{category}_round_*",
        f"{category}_round_*_part_*",
        "statistics",
    )
    dirs = glob.glob(pattern)
    return sorted(dirs)


def aggregate_csv(stats_dirs: list[str], csv_filename: str) -> pd.DataFrame | None:
    """
    Read <csv_filename> from each statistics dir, concatenate, deduplicate by
    the first column (entity ID), and sort by it.
    Returns None if no files are found.
    """
    frames = []
    missing = []

    for d in stats_dirs:
        path = os.path.join(d, csv_filename)
        if os.path.isfile(path):
            try:
                df = pd.read_csv(path)
                frames.append(df)
            except Exception as e:
                print(f"  [WARN] Could not read {path}: {e}")
        else:
            missing.append(path)

    if missing:
        print(f"  [INFO] {csv_filename}: {len(missing)} part(s) had no file (expected if processing incomplete)")

    if not frames:
        return None

    combined = pd.concat(frames, ignore_index=True)

    # Deduplicate on the entity-ID column (always the first column)
    id_col = combined.columns[0]
    before = len(combined)
    combined = combined.drop_duplicates(subset=[id_col], keep="first")
    after = len(combined)
    if before != after:
        print(f"  [INFO] {csv_filename}: dropped {before - after} duplicate row(s)")

    combined = combined.sort_values(by=id_col).reset_index(drop=True)
    return combined


# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    categories = find_categories(TS_DATA)
    if not categories:
        print(f"No category round folders found under {TS_DATA}")
        return

    print(f"Found {len(categories)} category/ies: {', '.join(categories)}\n")

    summary_lines = []

    for category in categories:
        print(f"=== {category} ===")
        stats_dirs = find_statistics_dirs(TS_DATA, category)
        print(f"  Parts found: {len(stats_dirs)}")

        if not stats_dirs:
            print(f"  [SKIP] No statistics dirs found for {category}\n")
            summary_lines.append(f"{category}: SKIPPED (no statistics dirs found)")
            continue

        # Output dir: ts_data/  (flat, no per-category subfolder)
        out_dir = TS_DATA

        cat_summary = [f"{category}: {len(stats_dirs)} part(s)"]

        for csv_name in CSV_FILES:
            df = aggregate_csv(stats_dirs, csv_name)

            if df is None:
                print(f"  [SKIP] {csv_name}: no data found across all parts")
                cat_summary.append(f"  {csv_name}: no data")
                continue

            out_path = os.path.join(out_dir, f"{category}_{csv_name}")
            df.to_csv(out_path, index=False)
            print(f"  {csv_name}: {len(df)} entities -> {out_path}")
            cat_summary.append(f"  {csv_name}: {len(df)} entities")

        summary_lines.append("\n".join(cat_summary))
        print()

    # Write summary report
    summary_path = os.path.join(TS_DATA, "STATISTICS", "aggregation_summary.txt")
    with open(summary_path, "w", encoding="utf-8") as f:
        f.write("Aggregation Summary\n")
        f.write("=" * 60 + "\n\n")
        f.write("\n\n".join(summary_lines))
        f.write("\n")
    print(f"Summary written to {summary_path}")


if __name__ == "__main__":
    main()