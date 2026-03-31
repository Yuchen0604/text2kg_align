import os
import json
import random

RAW_DIR = "dataset-raw"
OUTPUT_DIR = "dataset-shulffled"
LOG_DIR = "logs"

os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs(LOG_DIR, exist_ok=True)

OUTPUT_MERGED = os.path.join(OUTPUT_DIR, "merged.jsonl")
OUTPUT_TRAIN = os.path.join(OUTPUT_DIR, "train.jsonl")
OUTPUT_TEST = os.path.join(OUTPUT_DIR, "test.jsonl")
LOG_FILE = os.path.join(LOG_DIR, "dataset_prep_shulffled.log")


def parse_filename(fname):
    """
    Example: Q23_George_Washington_11968.json
    Return: qId, entity_name, pageId
    """
    base = fname.replace(".json", "")
    parts = base.split("_")
    qId = parts[0]
    pageId = parts[-1]
    entity_name = "_".join(parts[1:-1])
    return qId, entity_name, pageId


def reorder_fields(entry):
    """Ensure 'id' is the first field in JSON output."""
    new_entry = {"id": entry["id"]}
    for k, v in entry.items():
        if k != "id":
            new_entry[k] = v
    return new_entry


merged_data = []

# -----------------------
# Step 1: Load and merge
# -----------------------
for fname in os.listdir(RAW_DIR):
    if not fname.endswith(".json"):
        continue

    qId, entity_name, pageId = parse_filename(fname)
    path = os.path.join(RAW_DIR, fname)

    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    for unit in data:
        new_sentence_id = f"{pageId}_{unit['sentence_id']}"

        # update triple indexes
        new_triples = []
        for t in unit.get("triples", []):
            new_t = dict(t)
            new_t["triple_index"] = f"{qId}_{t['triple_index']}"
            new_triples.append(new_t)

        merged_data.append({
            "entity_name": entity_name,
            "sentence_id": new_sentence_id,
            "sentence": unit["sentence"],
            "triples": new_triples
        })


# -----------------------
# Step 2: Save merged jsonl
# -----------------------
with open(OUTPUT_MERGED, "w", encoding="utf-8") as fw:
    for item in merged_data:
        # merged has no id field
        fw.write(json.dumps(item, ensure_ascii=False) + "\n")


# -----------------------
# Step 3: Train/test split
# -----------------------
random.shuffle(merged_data)
n_total = len(merged_data)
n_train = int(n_total * 0.9)

train_set = merged_data[:n_train]
test_set = merged_data[n_train:]

# Add ordered id field
for i, d in enumerate(train_set, start=1):
    d["id"] = f"train_{i}"

for i, d in enumerate(test_set, start=1):
    d["id"] = f"test_{i}"

# -----------------------
# Step 4: Save train.jsonl
# -----------------------
with open(OUTPUT_TRAIN, "w", encoding="utf-8") as fw:
    for item in train_set:
        ordered = reorder_fields(item)
        fw.write(json.dumps(ordered, ensure_ascii=False) + "\n")

# -----------------------
# Step 5: Save test.jsonl
# -----------------------
with open(OUTPUT_TEST, "w", encoding="utf-8") as fw:
    for item in test_set:
        ordered = reorder_fields(item)
        fw.write(json.dumps(ordered, ensure_ascii=False) + "\n")

# -----------------------
# Step 6: Write log file
# -----------------------
with open(LOG_FILE, "w", encoding="utf-8") as logf:
    logf.write(f"Total merged entries: {n_total}\n")
    logf.write(f"Train entries: {len(train_set)}\n")
    logf.write(f"Test entries: {len(test_set)}\n")

print("Done! Files generated:")
print(f"- {OUTPUT_MERGED}")
print(f"- {OUTPUT_TRAIN}")
print(f"- {OUTPUT_TEST}")
print(f"- Log saved to {LOG_FILE}")
