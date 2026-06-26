import json
import os
from collections import defaultdict

DATA_DIR = "./re_data"
LOG_FILE = "./relation_analysis.log"

domain_relations = defaultdict(set)

for filename in os.listdir(DATA_DIR):
    if not filename.endswith(".jsonl"):
        continue
    filepath = os.path.join(DATA_DIR, filename)
    with open(filepath, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            data = json.loads(line)
            domain = data["category"]
            for triple in data["triples"]:
                domain_relations[domain].add(
                    (triple["predicate_id"], triple["predicate_label"])
                )

all_relations = set()
for relations in domain_relations.values():
    all_relations.update(relations)

lines = []

for domain in sorted(domain_relations.keys()):
    relations = sorted(domain_relations[domain], key=lambda x: x[1])
    lines.append(f"{'='*60}")
    lines.append(f"Domain: {domain}")
    lines.append(f"Unique relations: {len(relations)}")
    lines.append(f"{'='*60}")
    for pid, plabel in relations:
        lines.append(f"  {pid:<12} {plabel}")
    lines.append("")

lines.append(f"{'='*60}")
lines.append(f"TOTAL unique relations across all domains: {len(all_relations)}")
lines.append(f"{'='*60}")
all_sorted = sorted(all_relations, key=lambda x: x[1])
for pid, plabel in all_sorted:
    lines.append(f"  {pid:<12} {plabel}")

log_content = "\n".join(lines)
print(log_content)

with open(LOG_FILE, "w", encoding="utf-8") as f:
    f.write(log_content)

print(f"\nLog saved to {LOG_FILE}")