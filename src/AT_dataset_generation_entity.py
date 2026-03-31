import os
import json
import random

RAW_DIR = "dataset-raw"
OUTPUT_DIR = "dataset"
LOG_DIR = "logs"

os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs(LOG_DIR, exist_ok=True)

OUTPUT_MERGED = os.path.join(OUTPUT_DIR, "merged.jsonl")
OUTPUT_TRAIN = os.path.join(OUTPUT_DIR, "train.jsonl")
OUTPUT_VALID = os.path.join(OUTPUT_DIR, "valid.jsonl")
OUTPUT_TEST = os.path.join(OUTPUT_DIR, "test.jsonl")
LOG_FILE = os.path.join(LOG_DIR, "dataset_prep.log")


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


# -------------------------
# Step 1: Read & group by entity
# -------------------------
entity_to_entries = {}

for fname in os.listdir(RAW_DIR):
    if not fname.endswith(".json"):
        continue

    qId, entity_name, pageId = parse_filename(fname)
    path = os.path.join(RAW_DIR, fname)

    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    grouped_entries = []

    for unit in data:
        new_sentence_id = f"{pageId}_{unit['sentence_id']}"

        new_triples = []
        for t in unit.get("triples", []):
            new_t = dict(t)
            new_t["triple_index"] = f"{qId}_{t['triple_index']}"
            new_triples.append(new_t)

        grouped_entries.append({
            "entity_name": entity_name,
            "sentence_id": new_sentence_id,
            "sentence": unit["sentence"],
            "triples": new_triples
        })

    if entity_name not in entity_to_entries:
        entity_to_entries[entity_name] = []
    entity_to_entries[entity_name].extend(grouped_entries)

# Flatten merged data for saving
merged_data = [e for entries in entity_to_entries.values() for e in entries]

# -------------------------
# Step 2: Save merged.jsonl
# -------------------------
with open(OUTPUT_MERGED, "w", encoding="utf-8") as fw:
    for item in merged_data:
        fw.write(json.dumps(item, ensure_ascii=False) + "\n")

# -------------------------
# Step 3: Entity-level split (80/10/10)
# -------------------------
entities = list(entity_to_entries.keys())
random.shuffle(entities)

n_total_entities = len(entities)
n_train = int(n_total_entities * 0.8)
n_valid = int(n_total_entities * 0.1)
# remaining (~10%) → test
n_test = n_total_entities - n_train - n_valid

train_entities = set(entities[:n_train])
valid_entities = set(entities[n_train:n_train+n_valid])
test_entities = set(entities[n_train+n_valid:])

train_set = []
valid_set = []
test_set = []

for ent, entries in entity_to_entries.items():
    if ent in train_entities:
        train_set.extend(entries)
    elif ent in valid_entities:
        valid_set.extend(entries)
    else:
        test_set.extend(entries)

# -------------------------
# Step 4: Add id field (as first field)
# -------------------------
def reorder_with_id(entry_id, entry):
    new_entry = {"id": entry_id}
    for k, v in entry.items():
        new_entry[k] = v
    return new_entry

train_output = [reorder_with_id(f"train_{i}", e)
                for i, e in enumerate(train_set, start=1)]
valid_output = [reorder_with_id(f"valid_{i}", e)
                for i, e in enumerate(valid_set, start=1)]
test_output = [reorder_with_id(f"test_{i}", e)
               for i, e in enumerate(test_set, start=1)]

# -------------------------
# Step 5: Save train/valid/test jsonl
# -------------------------
with open(OUTPUT_TRAIN, "w", encoding="utf-8") as fw:
    for item in train_output:
        fw.write(json.dumps(item, ensure_ascii=False) + "\n")

with open(OUTPUT_VALID, "w", encoding="utf-8") as fw:
    for item in valid_output:
        fw.write(json.dumps(item, ensure_ascii=False) + "\n")

with open(OUTPUT_TEST, "w", encoding="utf-8") as fw:
    for item in test_output:
        fw.write(json.dumps(item, ensure_ascii=False) + "\n")

# -------------------------
# Step 6: Write log
# -------------------------
with open(LOG_FILE, "w", encoding="utf-8") as logf:
    logf.write(f"Total entities: {n_total_entities}\n")
    logf.write(f"Train entities: {len(train_entities)}\n")
    logf.write(f"Valid entities: {len(valid_entities)}\n")
    logf.write(f"Test entities: {len(test_entities)}\n\n")

    logf.write(f"Total merged entries: {len(merged_data)}\n")
    logf.write(f"Train entries: {len(train_set)}\n")
    logf.write(f"Valid entries: {len(valid_set)}\n")
    logf.write(f"Test entries: {len(test_set)}\n")

print("Done! Entity-level 80/10/10 split complete.")
print(f"Merged: {OUTPUT_MERGED}")
print(f"Train: {OUTPUT_TRAIN}")
print(f"Valid: {OUTPUT_VALID}")
print(f"Test: {OUTPUT_TEST}")
print(f"Log: {LOG_FILE}")
