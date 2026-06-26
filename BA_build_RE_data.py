import os
import json
from collections import defaultdict

# ── Paths ──────────────────────────────────────────────────────────────────────
ROOT           = "."
YES_DIR        = os.path.join(ROOT, "yes_data")          # 1-hop yes data
YES_2HOP_DIR   = os.path.join(ROOT, "yes_data_2hop")     # 2-hop yes data
TS_DIR         = os.path.join(ROOT, "ts_data")           # 1-hop triple-centric files
TS_2HOP_DIR    = os.path.join(ROOT, "ts_data_2hop")      # 2-hop sentence-centric files
RE_DIR         = os.path.join(ROOT, "re_data")
LOG_PATH       = os.path.join(ROOT, "re_logs", "re_log.txt")
UNMATCHED_PATH = os.path.join(ROOT, "re_logs", "re_unmatched.jsonl")

ROUND = 1
TS_2HOP_SUFFIX = "_triple_sentence_match.json"

# ── Helpers (1-hop) ────────────────────────────────────────────────────────────

def parse_key_1hop(key: str) -> tuple[int, str]:
    """
    1-hop key format: {triple_index}_{sentence_index}
    e.g. "8_1_4" -> triple_index=8, sentence_index="1_4"
    """
    parts = key.split("_", 1)
    return int(parts[0]), parts[1]


def build_entity_index_1hop(category: str) -> dict[str, str]:
    """
    Scan all part folders for the category and build a map:
      entity_id -> path to triple_sentence_match.json
    """
    index: dict[str, str] = {}
    cat_round_dir = os.path.join(TS_DIR, f"{category}_round_{ROUND}")
    if not os.path.isdir(cat_round_dir):
        return index

    for part_dir in sorted(os.listdir(cat_round_dir)):
        align_dir = os.path.join(cat_round_dir, part_dir, "align")
        if not os.path.isdir(align_dir):
            continue
        for entity_dir in os.listdir(align_dir):
            fpath = os.path.join(align_dir, entity_dir, "triple_sentence_match.json")
            if os.path.isfile(fpath):
                index[entity_dir] = fpath

    return index


def load_ts_file_1hop(fpath: str) -> dict[int, dict]:
    """Load triple_sentence_match.json and index by triple_index."""
    with open(fpath, encoding="utf-8") as f:
        records = json.load(f)
    return {r["triple_index"]: r for r in records}


# ── Helpers (2-hop) ────────────────────────────────────────────────────────────

def parse_key_2hop(key: str) -> tuple[str, str, str, str]:
    """
    2-hop key format: {sentence_index}_{subject_id}_{predicate_id}_{object_id}
    sentence_index itself may contain underscores, but the last three
    segments are always QID / PID / QID, so split from the right.
    e.g. "1_0_Q21088_P1412_Q188"
      -> sentence_index="1_0", subject="Q21088", predicate="P1412", object="Q188"
    """
    parts = key.split("_")
    subject_id, predicate_id, object_id = parts[-3], parts[-2], parts[-1]
    sentence_index = "_".join(parts[:-3])
    return sentence_index, subject_id, predicate_id, object_id


def build_entity_index_2hop(category: str) -> dict[str, str]:
    """
    Scan ts_data_2hop/{category}/ and build a map:
      entity_id -> path to {entity}_triple_sentence_match.json
    e.g. "Q3294_Clarity" -> ".../album/Q3294_Clarity_triple_sentence_match.json"
    """
    index: dict[str, str] = {}
    cat_dir = os.path.join(TS_2HOP_DIR, category)
    if not os.path.isdir(cat_dir):
        return index

    for fname in os.listdir(cat_dir):
        if not fname.endswith(TS_2HOP_SUFFIX):
            continue
        entity = fname[: -len(TS_2HOP_SUFFIX)]
        index[entity] = os.path.join(cat_dir, fname)

    return index


def load_ts_file_2hop(fpath: str) -> dict[str, dict]:
    """Load a 2-hop sentence-centric file and index by sentence_index."""
    with open(fpath, encoding="utf-8") as f:
        records = json.load(f)
    return {r["sentence_index"]: r for r in records}


# ── Shared grouping helpers ────────────────────────────────────────────────────

def get_sentence_slot(grouped: dict, entity: str, sentence_index: str,
                      sentence_text: str) -> dict:
    """
    Get or create the (entity, sentence_index) slot.
    If the slot already exists (e.g. created by 1-hop), keep the existing
    sentence text and ignore the new one.
    """
    if sentence_index not in grouped[entity]:
        grouped[entity][sentence_index] = {
            "sentence":  sentence_text,
            "triples":   [],
            "_spo_seen": set(),   # dedup by (subject_id, predicate_id, object_id)
        }
    return grouped[entity][sentence_index]


def add_triple(slot: dict, triple_entry: dict) -> bool:
    """Add a triple to a sentence slot, deduplicating by (s, p, o). Returns True if added."""
    spo = (triple_entry["subject_id"], triple_entry["predicate_id"], triple_entry["object_id"])
    if spo in slot["_spo_seen"]:
        return False
    slot["_spo_seen"].add(spo)
    slot["triples"].append(triple_entry)
    return True


# ── Main ───────────────────────────────────────────────────────────────────────

def build_re_data():
    os.makedirs(RE_DIR, exist_ok=True)
    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
    log_lines = []

    cats_1hop = set()
    if os.path.isdir(YES_DIR):
        cats_1hop = {os.path.splitext(f)[0] for f in os.listdir(YES_DIR) if f.endswith(".jsonl")}

    cats_2hop = set()
    if os.path.isdir(YES_2HOP_DIR):
        cats_2hop = {os.path.splitext(f)[0] for f in os.listdir(YES_2HOP_DIR) if f.endswith(".jsonl")}

    categories = sorted(cats_1hop | cats_2hop)

    with open(UNMATCHED_PATH, "w", encoding="utf-8") as unmatched_f:

        def log_unmatched(payload: dict):
            unmatched_f.write(json.dumps(payload, ensure_ascii=False) + "\n")

        for category in categories:
            re_path = os.path.join(RE_DIR, f"{category}.jsonl")

            entities_seen: set[str] = set()
            unmatched_1hop = 0
            unmatched_2hop = 0
            n_triples_1hop = 0
            n_triples_2hop = 0
            n_2hop_dropped_no_1hop = 0

            # grouped[entity][sentence_index] = {sentence, triples[], _spo_seen}
            grouped: dict[str, dict[str, dict]] = defaultdict(dict)

            # ══ Pass 1: 1-hop yes data ════════════════════════════════════════
            yes_path = os.path.join(YES_DIR, f"{category}.jsonl")
            if category in cats_1hop and os.path.isfile(yes_path):
                entity_index = build_entity_index_1hop(category)
                ts_cache: dict[str, dict[int, dict]] = {}

                with open(yes_path, encoding="utf-8") as yes_f:
                    for line in yes_f:
                        line = line.strip()
                        if not line:
                            continue
                        row = json.loads(line)
                        entity = row["entity"]
                        key    = row["key"]
                        entities_seen.add(entity)

                        triple_index, sentence_index = parse_key_1hop(key)

                        if entity not in entity_index:
                            unmatched_1hop += 1
                            log_unmatched({
                                "category": category, "entity": entity, "key": key,
                                "source": "1hop",
                                "reason": "entity_not_found_in_ts_data",
                            })
                            continue

                        fpath = entity_index[entity]
                        if fpath not in ts_cache:
                            ts_cache[fpath] = load_ts_file_1hop(fpath)
                        ts_records = ts_cache[fpath]

                        if triple_index not in ts_records:
                            unmatched_1hop += 1
                            log_unmatched({
                                "category": category, "entity": entity, "key": key,
                                "source": "1hop",
                                "reason": "triple_index_not_found",
                                "triple_index": triple_index,
                            })
                            continue

                        triple_record = ts_records[triple_index]

                        sentence_text = None
                        for s in triple_record["matched_sentences"]:
                            if s["sentence_index"] == sentence_index:
                                sentence_text = s["sentence"]
                                break

                        if sentence_text is None:
                            unmatched_1hop += 1
                            log_unmatched({
                                "category": category, "entity": entity, "key": key,
                                "source": "1hop",
                                "reason": "sentence_index_not_found",
                                "triple_index": triple_index,
                                "sentence_index": sentence_index,
                            })
                            continue

                        triple_entry = {
                            "hop":             1,
                            "triple_index":    triple_record["triple_index"],
                            "subject_id":      triple_record["subject_id"],
                            "subject_label":   triple_record["subject_label"],
                            "predicate_id":    triple_record["predicate_id"],
                            "predicate_label": triple_record["predicate_label"],
                            "object_id":       triple_record["object_id"],
                            "object_label":    triple_record["object_label"],
                        }

                        slot = get_sentence_slot(grouped, entity, sentence_index, sentence_text)
                        if add_triple(slot, triple_entry):
                            n_triples_1hop += 1

            # ══ Pass 2: 2-hop yes data ════════════════════════════════════════
            yes_2hop_path = os.path.join(YES_2HOP_DIR, f"{category}.jsonl")
            if category in cats_2hop and os.path.isfile(yes_2hop_path):
                entity_index_2hop = build_entity_index_2hop(category)
                ts_cache_2hop: dict[str, dict[str, dict]] = {}

                with open(yes_2hop_path, encoding="utf-8") as yes_f:
                    for line in yes_f:
                        line = line.strip()
                        if not line:
                            continue
                        row = json.loads(line)
                        entity = row["entity"]
                        key    = row["key"]
                        entities_seen.add(entity)

                        # yes_data_2hop should only contain yes decisions,
                        # but guard against accidental "no" lines anyway.
                        decision = row.get("decision", "")
                        if decision not in ("direct yes", "indirect yes"):
                            continue

                        sentence_index, subj_id, pred_id, obj_id = parse_key_2hop(key)

                        if entity not in entity_index_2hop:
                            unmatched_2hop += 1
                            log_unmatched({
                                "category": category, "entity": entity, "key": key,
                                "source": "2hop",
                                "reason": "entity_not_found_in_ts_data_2hop",
                            })
                            continue

                        fpath = entity_index_2hop[entity]
                        if fpath not in ts_cache_2hop:
                            ts_cache_2hop[fpath] = load_ts_file_2hop(fpath)
                        sent_records = ts_cache_2hop[fpath]

                        if sentence_index not in sent_records:
                            unmatched_2hop += 1
                            log_unmatched({
                                "category": category, "entity": entity, "key": key,
                                "source": "2hop",
                                "reason": "sentence_index_not_found",
                                "sentence_index": sentence_index,
                            })
                            continue

                        sent_record = sent_records[sentence_index]

                        # Find the matching triple in triples_2hop by (s, p, o)
                        triple_2hop = None
                        for t in sent_record.get("triples_2hop", []):
                            if (t["subject_id"] == subj_id
                                    and t["predicate_id"] == pred_id
                                    and t["object_id"] == obj_id):
                                triple_2hop = t
                                break

                        if triple_2hop is None:
                            unmatched_2hop += 1
                            log_unmatched({
                                "category": category, "entity": entity, "key": key,
                                "source": "2hop",
                                "reason": "triple_not_found_in_triples_2hop",
                                "sentence_index": sentence_index,
                                "subject_id": subj_id,
                                "predicate_id": pred_id,
                                "object_id": obj_id,
                            })
                            continue

                        # ── Augmentation-only rule ─────────────────────────────
                        # 2-hop triples are only attached to sentences that are
                        # already in the dataset via 1-hop yes data. Sentences
                        # with only 2-hop yes decisions are dropped, so the
                        # sentence set is identical with and without 2-hop
                        # (clean ablation: only the label set per sentence changes).
                        if sentence_index not in grouped[entity]:
                            n_2hop_dropped_no_1hop += 1
                            log_unmatched({
                                "category": category, "entity": entity, "key": key,
                                "source": "2hop",
                                "reason": "sentence_not_in_1hop_yes",
                                "sentence_index": sentence_index,
                            })
                            continue

                        triple_entry = {
                            "hop":             2,
                            "subject_id":      triple_2hop["subject_id"],
                            "subject_label":   triple_2hop["subject_label"],
                            "predicate_id":    triple_2hop["predicate_id"],
                            "predicate_label": triple_2hop["predicate_label"],
                            "object_id":       triple_2hop["object_id"],
                            "object_label":    triple_2hop["object_label"],
                            "via_object_id":   triple_2hop.get("via_object_id"),
                        }

                        slot = grouped[entity][sentence_index]
                        if add_triple(slot, triple_entry):
                            n_triples_2hop += 1

            # ══ Write re output ═══════════════════════════════════════════════
            total_sentences = 0
            triple_counts   = []

            with open(re_path, "w", encoding="utf-8") as re_f:
                for entity in sorted(grouped):
                    for sentence_index in sorted(grouped[entity]):
                        entry = grouped[entity][sentence_index]
                        n_triples = len(entry["triples"])
                        total_sentences += 1
                        triple_counts.append(n_triples)

                        re_f.write(json.dumps({
                            "category":    category,
                            "entity":      entity,
                            "sentence_id": sentence_index,
                            "sentence":    entry["sentence"],
                            "triples":     entry["triples"],
                        }, ensure_ascii=False) + "\n")

            avg_triples = round(sum(triple_counts) / len(triple_counts), 2) if triple_counts else 0
            max_triples = max(triple_counts) if triple_counts else 0

            log_lines.append("=" * 60)
            log_lines.append(f"CATEGORY: {category}")
            log_lines.append("=" * 60)
            log_lines.append(f"  Total entities            : {len(entities_seen)}")
            log_lines.append(f"  Unmatched (1-hop)         : {unmatched_1hop}")
            log_lines.append(f"  Unmatched (2-hop)         : {unmatched_2hop}")
            log_lines.append(f"  1-hop triples kept        : {n_triples_1hop}")
            log_lines.append(f"  2-hop triples kept        : {n_triples_2hop}")
            log_lines.append(f"  2-hop dropped (no 1-hop sentence): {n_2hop_dropped_no_1hop}")
            log_lines.append(f"  Total output sentences    : {total_sentences}")
            log_lines.append(f"  Avg triples per sentence  : {avg_triples}")
            log_lines.append(f"  Max triples per sentence  : {max_triples}")
            log_lines.append("")

    with open(LOG_PATH, "w", encoding="utf-8") as log_f:
        log_f.write("\n".join(log_lines) + "\n")

    print(f"Done. RE data written to : {RE_DIR}/")
    print(f"Log written to           : {LOG_PATH}")
    print(f"Unmatched written to     : {UNMATCHED_PATH}")


if __name__ == "__main__":
    build_re_data()