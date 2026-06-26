import os
import json
from collections import defaultdict
import random

# ── Paths ──────────────────────────────────────────────────────────────────────
ROOT        = "."
RE_DIR      = os.path.join(ROOT, "re_data")
OUTPUT_PATH = os.path.join(ROOT, "re_examples.jsonl")

SEED         = 42
TARGET_COUNTS = [1, 2, 3, 4, 5]

random.seed(SEED)

# ── Main ───────────────────────────────────────────────────────────────────────

def sample():
    categories = sorted(
        os.path.splitext(f)[0]
        for f in os.listdir(RE_DIR)
        if f.endswith(".jsonl")
    )

    with open(OUTPUT_PATH, "w", encoding="utf-8") as out_f:

        for category in categories:
            re_path = os.path.join(RE_DIR, f"{category}.jsonl")

            # Bucket entries by triple count
            buckets: dict[int, list[dict]] = defaultdict(list)
            with open(re_path, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    entry = json.loads(line)
                    n = len(entry["triples"])
                    if n in TARGET_COUNTS:
                        buckets[n].append(entry)

            # For each target count, pick one example — preferring diverse entities
            chosen: list[dict] = []
            used_entities: set[str] = set()

            for count in TARGET_COUNTS:
                candidates = buckets.get(count, [])
                if not candidates:
                    print(f"  [{category}] No sentence found with exactly {count} triple(s)")
                    continue

                # Prefer candidates from an entity not yet used
                fresh = [c for c in candidates if c["entity"] not in used_entities]
                pool  = fresh if fresh else candidates
                pick  = random.choice(pool)

                used_entities.add(pick["entity"])
                chosen.append({
                    "category":    category,
                    "triple_count": count,
                    "entity":      pick["entity"],
                    "sentence_id": pick["sentence_id"],
                    "sentence":    pick["sentence"],
                    "triples":     pick["triples"],
                })

            for entry in chosen:
                out_f.write(json.dumps(entry, ensure_ascii=False) + "\n")

            print(f"[{category}] sampled {len(chosen)}/{len(TARGET_COUNTS)} examples")

    print(f"\nDone. Examples written to: {OUTPUT_PATH}")


if __name__ == "__main__":
    sample()