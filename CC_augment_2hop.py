"""
augment_2hop.py

For each processed JSON file in ts_data_processed, augment each sentence
record with 2-hop triples found via string match against the local cache.
Applies the same predicate/object filter as 00_triples_filter.py before
doing string match.

Usage:
    python CC_augment_2hop.py --categories album human film \
                           --input_dir  C:/Users/yuche/Desktop/Wiki-S2T/ts_data_processed \
                           --cache_file C:/Users/yuche/Desktop/Wiki-S2T/qid_triple_cache.jsonl \
                           --output_dir C:/Users/yuche/Desktop/Wiki-S2T/ts_data_2hop

    # Process all categories found in input_dir:
    python CC_augment_2hop.py --input_dir ... --cache_file ... --output_dir ...

    # 
    python CC_augment_2hop.py --categories album building business film human human_settlement literary_work river asteroid chemical gene mountain   --input_dir  C:/Users/yuche/Desktop/Wiki-S2T/ts_data_processed  --cache_file C:/Users/yuche/Desktop/Wiki-S2T/qid_triple_cache.jsonl  --output_dir C:/Users/yuche/Desktop/Wiki-S2T/ts_data_2hop
    python CC_augment_2hop.py --categories asteroid chemical gene mountain   --input_dir  C:/Users/yuche/Desktop/Wiki-S2T/ts_data_processed  --cache_file C:/Users/yuche/Desktop/Wiki-S2T/qid_triple_cache.jsonl  --output_dir C:/Users/yuche/Desktop/Wiki-S2T/ts_data_2hop

    """

import argparse
import json
import re
from pathlib import Path
from collections import defaultdict


# ── Filter config (mirrors 00_triples_filter.py) ─────────────────────────────

FILTER = {
    "exclude_keywords": [
        "ID", "identifier", "entry", "code", "image", "logo", "media", "URL",
        "website", "coordinates", "audio", "tag", "Commons", "term", "Google",
        "URI", "Wikimedia", "WikiProject", "GitHub", "Facebook", "Twitter",
        "Instagram", "LinkedIn", "Reddit", "Pinterest", "YouTube", "username",
        "index", "handle", "uuid",
    ],
    "exclude_predicates": [
        "demonym", "exact match", "nighttime view", "3D model",
        "Dewey Decimal Classification",
    ],
    "exclude_predicate_ids": [
        "P4896", "P1036", "P1889", "P373", "P910", "P1213", "P213", "P898",
        "P1343", "P1559", "P734", "P735", "P2021", "P1477", "P3793", "P11924",
        "P13337", "P3761",
    ],
    "object_label_endswith": [".html"],
    "object_id_endswith":    [".svg"],
    "object_label_prefix_q": True,
}


def should_filter(triple: dict) -> bool:
    """Return True if this triple should be excluded (mirrors 00_triples_filter.py)."""
    pid        = triple.get("predicate_id", "") or ""
    plabel_raw = triple.get("predicate_label", "") or ""
    plabel     = plabel_raw.lower()
    oid        = triple.get("object_id", "") or ""
    olabel     = triple.get("object_label", "") or ""

    if pid in FILTER["exclude_predicate_ids"]:
        return True
    if any(re.search(rf"\b{k.lower()}\b", plabel) for k in FILTER["exclude_keywords"]):
        return True
    if plabel_raw in FILTER["exclude_predicates"]:
        return True
    if any(oid.endswith(suf) for suf in FILTER["object_id_endswith"]):
        return True
    if any(olabel.endswith(suf) for suf in FILTER["object_label_endswith"]):
        return True
    if FILTER["object_label_prefix_q"] and olabel.strip().startswith("Q"):
        return True
    return False


# ── Helpers ───────────────────────────────────────────────────────────────────

def is_valid_label(label: str) -> bool:
    """Skip empty labels or labels that are just a QID."""
    if not label:
        return False
    if re.match(r"^Q\d+$", label.strip()):
        return False
    return True


def make_pattern(label: str):
    """Compile a word-boundary regex for a label. Returns None on error."""
    try:
        return re.compile(r"\b" + re.escape(label.strip()) + r"\b", re.IGNORECASE)
    except re.error:
        return None


def load_cache(cache_file: Path) -> dict:
    """
    Load qid_triple_cache.jsonl into a dict:
        {qid: [{"predicate_id": ..., "predicate_label": ...,
                "object_id": ..., "object_label": ...}, ...]}
    Also pre-filters each triple list using should_filter.
    """
    print(f"Loading cache from {cache_file} ...")
    cache = {}
    with open(cache_file, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
                # Pre-filter at load time so augment_file never sees junk triples
                cache[rec["qid"]] = [
                    t for t in rec.get("triples", [])
                    if not should_filter(t)
                ]
            except Exception:
                continue
    print(f"Cache loaded: {len(cache)} QIDs\n")
    return cache


# ── Per-file augmentation ─────────────────────────────────────────────────────

def augment_file(data: list, cache: dict, subject_qid: str) -> tuple:
    """
    Augment a list of sentence records with 2-hop triples.

    Returns:
        augmented data (list),
        entity_stats (dict) for logging
    """
    entity_stats = {
        "n_sentences":           0,
        "n_1hop_triples":        0,
        "n_2hop_candidates":     0,   # after filter, before string match
        "n_2hop_matched":        0,
        "n_sentences_with_2hop": 0,
    }

    augmented = []

    for record in data:
        sentence  = record.get("sentence", "")
        one_hop   = record.get("triples", [])
        entity_stats["n_sentences"]    += 1
        entity_stats["n_1hop_triples"] += len(one_hop)

        two_hop_triples = []
        seen_2hop = set()   # (predicate_id, object_id) dedup within sentence

        for triple in one_hop:
            via_qid   = triple.get("object_id", "")
            via_label = triple.get("object_label", "")

            # Only process Q-entity objects that are in cache
            if not re.match(r"^Q\d+$", str(via_qid)):
                continue
            # Skip self-loop (2-hop subject same as 1-hop subject)
            if via_qid == subject_qid:
                continue

            cached_triples = cache.get(via_qid, [])
            # cache triples are already filtered by should_filter at load time

            for ct in cached_triples:
                obj_id    = ct.get("object_id", "")
                obj_label = ct.get("object_label", "")
                pred_id   = ct.get("predicate_id", "")

                entity_stats["n_2hop_candidates"] += 1

                # Skip invalid labels
                if not is_valid_label(obj_label):
                    continue

                # Dedup within this sentence
                key = (pred_id, obj_id)
                if key in seen_2hop:
                    continue

                # String match: does object_label appear in sentence?
                pattern = make_pattern(obj_label)
                if pattern is None:
                    continue

                if pattern.search(sentence):
                    seen_2hop.add(key)
                    entity_stats["n_2hop_matched"] += 1
                    two_hop_triples.append({
                        "subject_id":      via_qid,
                        "subject_label":   via_label,
                        "predicate_id":    pred_id,
                        "predicate_label": ct.get("predicate_label", ""),
                        "object_id":       obj_id,
                        "object_label":    obj_label,
                        "via_object_id":   via_qid,
                    })

        if two_hop_triples:
            entity_stats["n_sentences_with_2hop"] += 1

        new_record = dict(record)
        new_record["triples_2hop"] = two_hop_triples
        augmented.append(new_record)

    return augmented, entity_stats


# ── Logging ───────────────────────────────────────────────────────────────────

def format_category_log(category: str, all_entity_stats: list) -> str:
    n_entities = len(all_entity_stats)
    if n_entities == 0:
        return f"Category: {category}\n  No entities processed.\n"

    # Micro (pool all counts)
    micro = defaultdict(int)
    for s in all_entity_stats:
        for k, v in s.items():
            micro[k] += v

    def safe_div(a, b):
        return a / b if b else 0

    micro_1hop_per_sent  = safe_div(micro["n_1hop_triples"],        micro["n_sentences"])
    micro_2hop_per_sent  = safe_div(micro["n_2hop_matched"],         micro["n_sentences"])
    micro_sent_with_2hop = safe_div(micro["n_sentences_with_2hop"],  micro["n_sentences"]) * 100
    micro_match_rate     = safe_div(micro["n_2hop_matched"],         micro["n_2hop_candidates"]) * 100

    # Macro (avg of per-entity ratios)
    macro_1hop = sum(safe_div(s["n_1hop_triples"], s["n_sentences"]) for s in all_entity_stats) / n_entities
    macro_2hop = sum(safe_div(s["n_2hop_matched"], s["n_sentences"]) for s in all_entity_stats) / n_entities
    macro_sent_with_2hop = sum(
        safe_div(s["n_sentences_with_2hop"], s["n_sentences"]) * 100
        for s in all_entity_stats
    ) / n_entities
    macro_match_rate = sum(
        safe_div(s["n_2hop_matched"], s["n_2hop_candidates"]) * 100
        for s in all_entity_stats
    ) / n_entities

    sep = "-" * 60
    lines = [
        f"Category : {category}",
        sep,
        f"  Entities processed                    : {n_entities}",
        f"  Total sentences                       : {micro['n_sentences']}",
        f"  Total 1-hop triples                   : {micro['n_1hop_triples']}",
        f"  Total 2-hop candidates checked        : {micro['n_2hop_candidates']}",
        f"  Total 2-hop triples matched           : {micro['n_2hop_matched']}",
        f"",
        f"  Per-sentence 1-hop triples  macro: {macro_1hop:.3f}  |  micro: {micro_1hop_per_sent:.3f}",
        f"  Per-sentence 2-hop triples  macro: {macro_2hop:.3f}  |  micro: {micro_2hop_per_sent:.3f}",
        f"  Sentences with 2-hop match  macro: {macro_sent_with_2hop:.2f}%  |  micro: {micro_sent_with_2hop:.2f}%",
        f"  2-hop candidate match rate  macro: {macro_match_rate:.2f}%  |  micro: {micro_match_rate:.2f}%",
        "",
    ]
    return "\n".join(lines)


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--categories", nargs="+", default=None,
                        help="Category names to process (e.g. album human). "
                             "If omitted, all subdirectories in input_dir are processed.")
    parser.add_argument("--input_dir",  required=True,
                        help="Path to ts_data_processed/")
    parser.add_argument("--cache_file", required=True,
                        help="Path to qid_triple_cache.jsonl")
    parser.add_argument("--output_dir", required=True,
                        help="Path to output directory (e.g. ts_data_2hop/)")
    args = parser.parse_args()

    input_dir  = Path(args.input_dir)
    output_dir = Path(args.output_dir)
    cache_file = Path(args.cache_file)

    cache = load_cache(cache_file)

    if args.categories:
        categories = args.categories
    else:
        categories = [
            d.name for d in input_dir.iterdir()
            if d.is_dir() and not d.name.startswith(".")
        ]
    categories = sorted(categories)
    print(f"Categories to process: {categories}\n")

    output_dir.mkdir(parents=True, exist_ok=True)

    all_log_lines = [
        "=" * 60,
        "2-HOP AUGMENTATION LOG",
        "=" * 60,
        f"Input dir  : {input_dir}",
        f"Cache file : {cache_file}",
        f"Output dir : {output_dir}",
        "",
    ]

    for category in categories:
        cat_input_dir  = input_dir  / category
        cat_output_dir = output_dir / category

        if not cat_input_dir.exists():
            print(f"[WARN] Category directory not found: {cat_input_dir}, skipping.")
            continue

        cat_output_dir.mkdir(parents=True, exist_ok=True)
        json_files = sorted(cat_input_dir.glob("*.json"))
        print(f"Processing [{category}]: {len(json_files)} files ...")

        all_entity_stats = []

        for filepath in json_files:
            qid_match   = re.match(r"^(Q\d+)_", filepath.name)
            subject_qid = qid_match.group(1) if qid_match else ""

            try:
                with open(filepath, encoding="utf-8") as f:
                    data = json.load(f)
            except Exception as e:
                print(f"  [WARN] Could not read {filepath}: {e}")
                continue

            augmented, entity_stats = augment_file(data, cache, subject_qid)
            all_entity_stats.append(entity_stats)

            out_path = cat_output_dir / filepath.name
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(augmented, f, ensure_ascii=False, indent=2)

        cat_log_text = format_category_log(category, all_entity_stats)
        cat_log_path = cat_output_dir / f"{category}_augmentation_log.txt"
        cat_log_path.write_text(cat_log_text, encoding="utf-8")

        print(cat_log_text)
        all_log_lines.append(cat_log_text)

    combined_log = output_dir / "augmentation_log_all.txt"
    combined_log.write_text("\n".join(all_log_lines), encoding="utf-8")
    print(f"Combined log written to: {combined_log}")
    print("Done.")


if __name__ == "__main__":
    main()