import os
import json
from pathlib import Path

def count_lines(path):
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        return sum(1 for _ in f)

def main():
    PROJECT_ROOT = Path(__file__).parent.parent
    DATA_DIR = PROJECT_ROOT / "data-1"
    merged_root = DATA_DIR / "merged-data"
    output_path = DATA_DIR / "statistics" / "evaluation_results_consistency_checking.txt"

    total_folders = 0
    empty_files = []
    fewer_lines = []
    more_lines = []

    for sub in os.listdir(merged_root):
        sub_path = os.path.join(merged_root, sub)
        if not os.path.isdir(sub_path):
            continue

        total_folders += 1

        eval_result_path = os.path.join(sub_path, "evaluation_results.jsonl")
        eval_prompt_path = os.path.join(sub_path, "evaluate_prompt.jsonl")

        result_lines = count_lines(eval_result_path)
        prompt_lines = count_lines(eval_prompt_path)

        # Empty file case
        if result_lines == 0:
            empty_files.append(sub)
            continue

        # Only check if both files exist and result file not empty
        if result_lines is not None and prompt_lines is not None:
            if result_lines < prompt_lines:
                fewer_lines.append(sub)
            elif result_lines > prompt_lines:
                more_lines.append(sub)

    # Write output
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(f"Total subfolders: {total_folders}\n")
        f.write(f"Subfolders with empty evaluation_results.jsonl: {len(empty_files)}\n")
        f.write("List:\n")
        for s in empty_files:
            f.write(f"  {s}\n")

        f.write("\nSubfolders with fewer lines than evaluate_prompt.jsonl: "
                f"{len(fewer_lines)}\nList:\n")
        for s in fewer_lines:
            f.write(f"  {s}\n")

        f.write("\nSubfolders with more lines than evaluate_prompt.jsonl: "
                f"{len(more_lines)}\nList:\n")
        for s in more_lines:
            f.write(f"  {s}\n")

    print("Done. Results saved to:", output_path)

if __name__ == "__main__":
    main()
