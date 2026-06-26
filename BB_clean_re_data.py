import json
import os
import re
from collections import defaultdict

DATA_DIR = "./re_data"
LOG_DIR = "./logs"
os.makedirs(LOG_DIR, exist_ok=True)

# ── Sentence cleaning patterns ─────────────────────────────────────────────────

PATTERNS = [
    r'\*\*Content Chunk:\*\*\n\n',
    r'\*\*Resolved Content Chunk:\*\*\n\n',
]

def clean_sentence(sentence):
    cleaned = sentence
    for pattern in PATTERNS:
        cleaned = re.sub(pattern, '', cleaned, flags=re.DOTALL)
    return cleaned.strip()

# ── Triple filtering (invalid subject/object IDs) ─────────────────────────────

_PROPERTY_RE = re.compile(r"^P\d+$")

def is_property_or_uri(entity_id: str) -> bool:
    """
    True if the ID is a Wikidata property (e.g. "P106") or a raw URI
    (e.g. "http://www.wikidata.org/entity/P106"). These slipped through
    the augment_2hop.py filter and must not stay in the RE dataset.
    """
    if not isinstance(entity_id, str):
        return False
    if _PROPERTY_RE.match(entity_id):
        return True
    if entity_id.startswith("http://") or entity_id.startswith("https://"):
        return True
    return False


def filter_triples(triples):
    """
    Split triples into (kept, removed) based on subject_id / object_id validity.
    """
    kept, removed = [], []
    for t in triples:
        if is_property_or_uri(t.get("object_id", "")) or is_property_or_uri(t.get("subject_id", "")):
            removed.append(t)
        else:
            kept.append(t)
    return kept, removed


# ── Stats ──────────────────────────────────────────────────────────────────────

stats = defaultdict(lambda: {
    "total_sentences": 0,
    "affected_sentences": 0,
    "pattern_counts": defaultdict(int),
    "removed_triples": 0,
    "removed_triples_by_hop": defaultdict(int),
    "sentences_with_removed_triples": 0,
    "dropped_empty_sentences": 0,
})

log_lines = []
removed_triples_log = []   # full records of removed triples, for auditing

for filename in sorted(os.listdir(DATA_DIR)):
    if not filename.endswith(".jsonl"):
        continue

    filepath = os.path.join(DATA_DIR, filename)
    output_path = os.path.join(DATA_DIR, filename)  # overwrite in place

    cleaned_lines = []

    with open(filepath, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue

            data = json.loads(line)
            category = data["category"]
            sentence = data["sentence"]

            stats[category]["total_sentences"] += 1

            # ── 1. Sentence pattern cleaning ───────────────────────────────────
            matched_patterns = []
            for pattern in PATTERNS:
                if re.search(pattern, sentence):
                    matched_patterns.append(pattern)
                    stats[category]["pattern_counts"][pattern] += 1

            if matched_patterns:
                stats[category]["affected_sentences"] += 1
                data["sentence"] = clean_sentence(sentence)

            # ── 2. Triple filtering (property / URI ids) ───────────────────────
            kept, removed = filter_triples(data.get("triples", []))

            if removed:
                stats[category]["sentences_with_removed_triples"] += 1
                stats[category]["removed_triples"] += len(removed)
                for t in removed:
                    hop = t.get("hop", "unknown")
                    stats[category]["removed_triples_by_hop"][hop] += 1
                    removed_triples_log.append(json.dumps({
                        "category":    category,
                        "entity":      data.get("entity"),
                        "sentence_id": data.get("sentence_id"),
                        "triple":      t,
                    }, ensure_ascii=False))
                data["triples"] = kept

            # ── 3. Drop records left with no triples ──────────────────────────
            if not data["triples"]:
                stats[category]["dropped_empty_sentences"] += 1
                continue

            cleaned_lines.append(json.dumps(data, ensure_ascii=False))

    # overwrite with cleaned data
    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n".join(cleaned_lines) + "\n")

# ── Removed triples audit file ─────────────────────────────────────────────────

removed_path = os.path.join(LOG_DIR, "removed_triples.jsonl")
with open(removed_path, "w", encoding="utf-8") as f:
    if removed_triples_log:
        f.write("\n".join(removed_triples_log) + "\n")

# ── Report ─────────────────────────────────────────────────────────────────────

log_lines.append("=" * 60)
log_lines.append("DATA CLEANING REPORT")
log_lines.append("=" * 60)
log_lines.append("")

total_affected = 0
total_sentences = 0
total_removed_triples = 0
total_dropped_sentences = 0

for category in sorted(stats.keys()):
    s = stats[category]
    total_sentences += s["total_sentences"]
    total_affected += s["affected_sentences"]
    total_removed_triples += s["removed_triples"]
    total_dropped_sentences += s["dropped_empty_sentences"]

    log_lines.append(f"Category: {category}")
    log_lines.append(f"  Total sentences          : {s['total_sentences']}")
    log_lines.append(f"  Affected sentences (text): {s['affected_sentences']}")
    log_lines.append(f"  Affected rate (text)     : {s['affected_sentences'] / s['total_sentences'] * 100:.2f}%")
    for pattern, count in s["pattern_counts"].items():
        readable = pattern.replace(r'\*\*', '**').replace(r'\s*', ' ').replace(r'\\n\\n', '\\n\\n')
        log_lines.append(f"  Pattern [{readable}]: {count} hits")
    log_lines.append(f"  Removed triples          : {s['removed_triples']}")
    for hop, count in sorted(s["removed_triples_by_hop"].items(), key=lambda x: str(x[0])):
        log_lines.append(f"    hop={hop}: {count}")
    log_lines.append(f"  Sentences w/ removed     : {s['sentences_with_removed_triples']}")
    log_lines.append(f"  Dropped (no triples left): {s['dropped_empty_sentences']}")
    log_lines.append("")

log_lines.append("=" * 60)
log_lines.append("TOTAL SUMMARY")
log_lines.append("=" * 60)
log_lines.append(f"Total sentences        : {total_sentences}")
log_lines.append(f"Total affected (text)  : {total_affected}")
log_lines.append(f"Overall rate (text)    : {total_affected / total_sentences * 100:.2f}%")
log_lines.append(f"Total removed triples  : {total_removed_triples}")
log_lines.append(f"Total dropped sentences: {total_dropped_sentences}")

log_content = "\n".join(log_lines)
print(log_content)

log_path = os.path.join(LOG_DIR, "cleaning_report.log")
with open(log_path, "w", encoding="utf-8") as f:
    f.write(log_content)

print(f"\nCleaned files saved in {DATA_DIR}")
print(f"Removed triples saved to {removed_path}")
print(f"Log saved to {log_path}")