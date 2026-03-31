import os
import json
import csv
from pathlib import Path

def main():
    PROJECT_ROOT = Path(__file__).parent.parent
    DATA_DIR = PROJECT_ROOT / "data-1"
    parsed_folder = DATA_DIR / "parsed_evaluation"
    output_path = DATA_DIR / "statistics" / "parsed_eval_statistics.csv"

    os.makedirs("statistics", exist_ok=True)

    rows = []

    total = {
        "total": 0,
        "Q1_yes": 0,
        "Q1_no": 0,
        "Q1_not_sure": 0,
        "Q2_A": 0,
        "Q2_B": 0,
        "Q2_C": 0,
        "Q2_D": 0
    }

    for file in os.listdir(parsed_folder):
        if not file.endswith(".json"):
            continue

        subname = file.replace(".json", "")
        filepath = os.path.join(parsed_folder, file)

        # read file
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)

        count_total = len(data)
        q1_yes = q1_no = q1_not = 0
        q2_A = q2_B = q2_C = q2_D = 0

        for obj in data:
            q1 = obj.get("llm_Q1", "").strip()
            q2 = obj.get("llm_Q2", "").strip().upper()

            # count Q1
            if q1 == "Yes":
                q1_yes += 1
            elif q1 == "No":
                q1_no += 1
            elif q1 == "Not sure":
                q1_not += 1

            # count Q2
            if q2 == "A":
                q2_A += 1
            elif q2 == "B":
                q2_B += 1
            elif q2 == "C":
                q2_C += 1
            elif q2 == "D":
                q2_D += 1

        # check condition
        AB_equals_Q1Yes = (q2_A + q2_B) == q1_yes

        # append row
        rows.append([
            subname,
            count_total,
            q1_yes,
            q1_no,
            q1_not,
            q2_A,
            q2_B,
            q2_C,
            q2_D,
            AB_equals_Q1Yes
        ])

        # accumulate totals
        total["total"] += count_total
        total["Q1_yes"] += q1_yes
        total["Q1_no"] += q1_no
        total["Q1_not_sure"] += q1_not
        total["Q2_A"] += q2_A
        total["Q2_B"] += q2_B
        total["Q2_C"] += q2_C
        total["Q2_D"] += q2_D

    # write CSV
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)

        writer.writerow([
            "folder", "total",
            "Q1_yes", "Q1_no", "Q1_not_sure",
            "Q2_A", "Q2_B", "Q2_C", "Q2_D",
            "AB_equals_Q1Yes"
        ])

        for row in rows:
            writer.writerow(row)

        # final total row
        writer.writerow([
            "TOTAL",
            total["total"],
            total["Q1_yes"],
            total["Q1_no"],
            total["Q1_not_sure"],
            total["Q2_A"],
            total["Q2_B"],
            total["Q2_C"],
            total["Q2_D"],
            ""   # no True/False for total row
        ])

    print("Saved CSV to:", output_path)


if __name__ == "__main__":
    main()
