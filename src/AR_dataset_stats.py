import os
import json
import csv
from pathlib import Path

def main():
    PROJECT_ROOT = Path(__file__).parent.parent
    DATA_DIR = PROJECT_ROOT / "data-1"
    dataset_folder = DATA_DIR / "dataset-raw"
    output_path = DATA_DIR / "statistics" / "dataset_statistics.csv"

    os.makedirs("statistics", exist_ok=True)

    rows = []
    total_sentences_sum = 0

    for file in os.listdir(dataset_folder):
        if not file.endswith(".json"):
            continue

        subname = file.replace(".json", "")
        filepath = os.path.join(dataset_folder, file)

        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)

        total_sentences = len(data)
        total_sentences_sum += total_sentences

        triple_counts = [len(item.get("triples", [])) for item in data]

        if triple_counts:
            triples_min = min(triple_counts)
            triples_max = max(triple_counts)
            triples_avg = sum(triple_counts) / len(triple_counts)
        else:
            triples_min = triples_max = triples_avg = 0

        rows.append([
            subname,
            total_sentences,
            triples_min,
            triples_max,
            round(triples_avg, 4)
        ])

    # write CSV
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)

        writer.writerow([
            "folder",
            "total_sentences",
            "triples_min",
            "triples_max",
            "triples_avg"
        ])

        for row in rows:
            writer.writerow(row)

        # summary row
        writer.writerow([
            "TOTAL",
            total_sentences_sum,
            "",
            "",
            ""
        ])

    print("Saved CSV to:", output_path)


if __name__ == "__main__":
    main()
