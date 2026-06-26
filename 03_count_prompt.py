import os
from pathlib import Path

ROOT = Path(__file__).parent
EVAL_DIR = ROOT / "eval_prompt"
LOG_DIR = ROOT / "logs"
LOG_DIR.mkdir(exist_ok=True)

LOG_FILE = LOG_DIR / "eval_prompt_count.log"

def count_lines(file_path: Path) -> int:
    with open(file_path, "r", encoding="utf-8") as f:
        return sum(1 for _ in f)

with open(LOG_FILE, "w", encoding="utf-8") as log:
    for category_dir in EVAL_DIR.iterdir():
        if not category_dir.is_dir():
            continue

        category = category_dir.name

        for part_dir in category_dir.iterdir():
            if not part_dir.is_dir():
                continue

            part = part_dir.name
            total_lines = 0

            for file in part_dir.rglob("*_prompt.jsonl"):
                total_lines += count_lines(file)

            log_line = f"{category} | {part} | {total_lines}\n"
            print(log_line.strip())
            log.write(log_line)

print(f"\nSaved to: {LOG_FILE}")