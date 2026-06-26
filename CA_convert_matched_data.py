"""
process_ts_data.py

Step 1: Collect all triple_sentence_match.json files, rename and organize into 10 output folders.
Step 2: Restructure data from triple-centric to sentence-centric, filtering only Q-entity objects.
Log:    Per-category entity counts and Q-object ratio statistics (macro and micro average).

Output structure:
  ts_data_processed/
    part_1/ ... part_10/
      {QID}_{EntityName}_triple_sentence_match.json   (sentence-centric format)
    processing_log.txt
"""

import os
import json
import re
from collections import defaultdict

# ── Config ────────────────────────────────────────────────────────────────────
TS_DATA_DIR = r"C:\Users\yuche\Desktop\Wiki-S2T\ts_data_B"
OUTPUT_DIR  = r"C:\Users\yuche\Desktop\Wiki-S2T\ts_data_processed_B"
LOG_FILE    = os.path.join(OUTPUT_DIR, "processing_log.txt")
NUM_PARTS   = 10
FILENAME_IN = "triple_sentence_match.json"


# ── Helpers ───────────────────────────────────────────────────────────────────

def is_q_entity(object_id: str) -> bool:
    """Return True if object_id is a Wikidata Q-entity (e.g. Q932586)."""
    return bool(re.match(r"^Q\d+$", str(object_id)))


def restructure_to_sentence_centric(triples: list) -> list:
    """
    Convert triple-centric list to sentence-centric list.
    Only triples whose object_id is a Q-entity are kept.
    Each output record: {sentence_index, sentence, triples: [...]}
    """
    sentence_map: dict[str, dict] = {}

    for triple in triples:
        if not is_q_entity(triple.get("object_id", "")):
            continue

        triple_info = {
            "triple_index":          triple.get("triple_index"),
            "subject_id":            triple.get("subject_id"),
            "subject_label":         triple.get("subject_label"),
            "predicate_id":          triple.get("predicate_id"),
            "predicate_label":       triple.get("predicate_label"),
            "object_id":             triple.get("object_id"),
            "object_label":          triple.get("object_label"),
            "predicate_description": triple.get("predicate_description"),
        }

        for sent in triple.get("matched_sentences", []):
            sidx = sent["sentence_index"]
            if sidx not in sentence_map:
                sentence_map[sidx] = {
                    "sentence_index": sidx,
                    "sentence":       sent["sentence"],
                    "triples":        [],
                }
            sentence_map[sidx]["triples"].append(triple_info)

    # Sort by sentence_index for deterministic output
    return sorted(sentence_map.values(), key=lambda x: x["sentence_index"])


def q_ratio_stats_for_entity(triples: list) -> dict:
    """
    For one entity's raw triple list (before Q-filtering), compute:
      - macro_entity: average of per-sentence Q-ratios  (used for macro avg up the chain)
      - micro_q / micro_total: raw counts               (used for micro avg up the chain)

    The unit of analysis is sentence: for each sentence we compute
    (Q-triples / total triples), then average over sentences for macro.
    """
    # sentence_index -> [q_count, total_count]
    sentence_counts: dict[str, list] = defaultdict(lambda: [0, 0])

    for triple in triples:
        is_q = is_q_entity(triple.get("object_id", ""))
        for sent in triple.get("matched_sentences", []):
            sidx = sent["sentence_index"]
            sentence_counts[sidx][1] += 1
            if is_q:
                sentence_counts[sidx][0] += 1

    if not sentence_counts:
        return {"macro_entity": None, "micro_q": 0, "micro_total": 0}

    per_sentence_ratios = [
        q / total
        for q, total in sentence_counts.values()
        if total > 0
    ]
    macro_entity = sum(per_sentence_ratios) / len(per_sentence_ratios)
    micro_q      = sum(v[0] for v in sentence_counts.values())
    micro_total  = sum(v[1] for v in sentence_counts.values())

    return {
        "macro_entity": macro_entity,
        "micro_q":      micro_q,
        "micro_total":  micro_total,
    }


# ── Discovery ─────────────────────────────────────────────────────────────────

def discover_files(ts_data_dir: str) -> list:
    """
    Walk ts_data and return one dict per found triple_sentence_match.json:
      {category, part (int), entity_dir, filepath}
    """
    records = []

    for category_round in os.listdir(ts_data_dir):
        # e.g. album_round_1
        m = re.match(r"^(.+)_round_1$", category_round)
        if not m:
            continue
        category = m.group(1)
        category_round_path = os.path.join(ts_data_dir, category_round)
        if not os.path.isdir(category_round_path):
            continue

        for part_dir in os.listdir(category_round_path):
            # e.g. album_round_1_200_part_3
            pm = re.match(r".+_part_(\d+)$", part_dir)
            if not pm:
                continue
            part_num   = int(pm.group(1))
            align_path = os.path.join(category_round_path, part_dir, "align")
            if not os.path.isdir(align_path):
                continue

            for entity_dir in os.listdir(align_path):
                filepath = os.path.join(align_path, entity_dir, FILENAME_IN)
                if os.path.isfile(filepath):
                    records.append({
                        "category":   category,
                        "part":       part_num,
                        "entity_dir": entity_dir,  # e.g. Q2001_Stanley_Kubrick
                        "filepath":   filepath,
                    })

    return records


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    # Create output root (category subfolders created on demand)
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    records = discover_files(TS_DATA_DIR)
    print(f"Found {len(records)} entity files. Processing...")

    # Stats accumulators per category
    cat_stats: dict[str, dict] = defaultdict(lambda: {
        "entities":     set(),    # entity_dir strings (for dedup count)
        "macro_ratios": [],       # one float per entity
        "micro_q":      0,
        "micro_total":  0,
    })

    errors = []

    for rec in records:
        category   = rec["category"]
        part_num   = rec["part"]
        entity_dir = rec["entity_dir"]
        filepath   = rec["filepath"]

        # Read source JSON
        with open(filepath, encoding="utf-8") as f:
            try:
                raw = json.load(f)
            except json.JSONDecodeError as e:
                msg = f"[WARN] JSON error in {filepath}: {e}"
                print(msg)
                errors.append(msg)
                continue

        # Normalise to a flat list of triples
        if isinstance(raw, list):
            triples = raw
        elif isinstance(raw, dict):
            # Try common wrapper keys, else wrap the dict itself
            triples = raw.get("triples", raw.get("data", [raw]))
        else:
            msg = f"[WARN] Unexpected top-level type in {filepath}"
            print(msg)
            errors.append(msg)
            continue

        # Accumulate stats (uses unfiltered triples)
        cat_stats[category]["entities"].add(entity_dir)
        stats = q_ratio_stats_for_entity(triples)
        if stats["macro_entity"] is not None:
            cat_stats[category]["macro_ratios"].append(stats["macro_entity"])
        cat_stats[category]["micro_q"]     += stats["micro_q"]
        cat_stats[category]["micro_total"] += stats["micro_total"]

        # Restructure and filter
        sentence_centric = restructure_to_sentence_centric(triples)

        # Write output
        cat_out_dir  = os.path.join(OUTPUT_DIR, category)
        os.makedirs(cat_out_dir, exist_ok=True)
        out_filename = f"{entity_dir}_{FILENAME_IN}"
        out_path     = os.path.join(cat_out_dir, out_filename)
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(sentence_centric, f, ensure_ascii=False, indent=2)

    # ── Build log ──────────────────────────────────────────────────────────────
    lines = []
    sep   = "=" * 70

    lines += [
        sep,
        "PROCESSING LOG",
        sep,
        f"Source : {TS_DATA_DIR}",
        f"Output : {OUTPUT_DIR}",
        f"Total entity files found: {len(records)}",
    ]
    if errors:
        lines.append(f"Warnings / errors       : {len(errors)}")
    lines.append("")

    grand_entities   = 0
    grand_macro_vals = []
    grand_micro_q    = 0
    grand_micro_tot  = 0

    lines.append("PER-CATEGORY BREAKDOWN")
    lines.append("-" * 70)

    for category in sorted(cat_stats.keys()):
        s           = cat_stats[category]
        n_entities  = len(s["entities"])
        macro_vals  = s["macro_ratios"]
        micro_q     = s["micro_q"]
        micro_total = s["micro_total"]

        macro_pct = (sum(macro_vals) / len(macro_vals) * 100) if macro_vals  else float("nan")
        micro_pct = (micro_q / micro_total * 100)             if micro_total else float("nan")

        grand_entities   += n_entities
        grand_macro_vals += macro_vals
        grand_micro_q    += micro_q
        grand_micro_tot  += micro_total

        lines += [
            f"Category : {category}",
            f"  Entities processed            : {n_entities}",
            f"  --- Q-object ratio (per sentence, then averaged up) ---",
            f"  Macro avg  (entity -> category): {macro_pct:.2f}%",
            f"    Interpretation: average over entities of each entity's",
            f"    average per-sentence Q-triple ratio",
            f"  Micro avg  (pooled counts)     : {micro_pct:.2f}%",
            f"    Interpretation: total Q-triples {micro_q} / total triples {micro_total}",
            f"    across all sentences in this category",
            "",
        ]

    grand_macro = (sum(grand_macro_vals) / len(grand_macro_vals) * 100) if grand_macro_vals else float("nan")
    grand_micro = (grand_micro_q / grand_micro_tot * 100)               if grand_micro_tot  else float("nan")

    lines += [
        sep,
        "OVERALL TOTALS",
        f"  Total entities               : {grand_entities}",
        f"  Q-object ratio (macro avg)   : {grand_macro:.2f}%",
        f"  Q-object ratio (micro avg)   : {grand_micro:.2f}%",
        sep,
    ]

    if errors:
        lines += ["", "WARNINGS / ERRORS", "-" * 70] + errors

    log_text = "\n".join(lines)
    print("\n" + log_text)
    with open(LOG_FILE, "w", encoding="utf-8") as f:
        f.write(log_text)
    print(f"\nLog written to: {LOG_FILE}")
    print("Done.")


if __name__ == "__main__":
    main()