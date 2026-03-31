import os
import json
import random


def main():
    parsed_folder = "parsed_evaluation"
    output_folder = "subset_outputs"
    statistics_folder = "statistics"

    os.makedirs(output_folder, exist_ok=True)
    os.makedirs(statistics_folder, exist_ok=True)

    # Storage for each Q2 category
    Q2_groups = {"A": [], "B": [], "C": [], "D": []}

    # ---- Step 1: Read all parsed_evaluation files ----
    for file in os.listdir(parsed_folder):
        if not file.endswith(".json"):
            continue

        filepath = os.path.join(parsed_folder, file)
        source = file.replace(".json", "")

        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)

        for entry in data:
            q2 = str(entry.get("llm_Q2", "")).strip().upper()
            if q2 in Q2_groups:
                entry["source"] = source
                Q2_groups[q2].append(entry)

    # ---- Step 2: Save full-group outputs ----
    for label, items in Q2_groups.items():
        out_path = os.path.join(output_folder, f"subset_Q2_{label}.json")
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(items, f, indent=2, ensure_ascii=False)

    # ---- Step 3: Determine selection counts for final subset ----
    target_total = 200
    ratio = {"A": 2, "B": 5, "C": 1, "D": 2}
    total_ratio = sum(ratio.values())

    target_counts = {
        label: int(target_total * ratio[label] / total_ratio)
        for label in ratio
    }

    # ---- Step 4: Sample from each group ----
    final_subset = []
    statistics_lines = []

    for label in ["A", "B", "C", "D"]:
        group = Q2_groups[label]
        n_available = len(group)
        n_target = target_counts[label]

        if n_available <= n_target:
            selected = group[:]      # take all
            msg = f"Category {label}: taking ALL {n_available}, below target {n_target}"
        else:
            selected = random.sample(group, n_target)
            msg = f"Category {label}: selected {n_target} out of {n_available}"

        statistics_lines.append(msg)
        final_subset.extend(selected)

    # ---- Step 5: Assign unique IDs ----
    for idx, entry in enumerate(final_subset, start=1):
        entry["id"] = f"eval_{idx}"

    # ---- Step 6: Save final subset ----
    final_out = os.path.join(output_folder, "subset_final.json")
    with open(final_out, "w", encoding="utf-8") as f:
        json.dump(final_subset, f, indent=2, ensure_ascii=False)

    # ---- Step 7: Save statistics ----
    stat_file = os.path.join(statistics_folder, "Q2_distribution.log")
    with open(stat_file, "w", encoding="utf-8") as f:
        f.write("=== Q2 Category Counts ===\n")
        for label in ["A", "B", "C", "D"]:
            f.write(f"{label}: {len(Q2_groups[label])}\n")

        f.write("\n=== Selection Targets ===\n")
        for label in ["A", "B", "C", "D"]:
            f.write(f"{label}: target {target_counts[label]}\n")

        f.write("\n=== Final Subset ===\n")
        for line in statistics_lines:
            f.write(line + "\n")

        f.write(f"\nTOTAL final subset size: {len(final_subset)}\n")

    print("Subset generation completed.")
    print(f"Saved outputs to: {output_folder}")
    print(f"Saved stats to: {stat_file}")


if __name__ == "__main__":
    main()
