"""
CE_gen_2hop_eval_prompts.py

Generate LLM-as-judge evaluation prompts for 2-hop triples.
For each (sentence, 2-hop triple) pair, generate a prompt in the same
format as the 1-hop evaluation prompts.

Usage:
    # All categories
    python CE_gen_2hop_eval_prompts.py --input_dir  C:/Users/yuche/Desktop/Wiki-S2T/ts_data_2hop
                                    --output_dir C:/Users/yuche/Desktop/Wiki-S2T/eval_prompt_2hop

    # Specific categories
    python CE_gen_2hop_eval_prompts.py --input_dir  C:/Users/yuche/Desktop/Wiki-S2T/ts_data_2hop
                                    --output_dir C:/Users/yuche/Desktop/Wiki-S2T/eval_prompt_2hop
                                    --categories album human film
"""

import argparse
import json
import logging
import sys
from pathlib import Path


# ── Prompt template (mirrors 1-hop 02_gen_prompt.py) ─────────────────────────

def get_user_query_template() -> str:
    return """
    Strictly follow the system instruction to perform the entailment judgment for the following sentence and triple:

    【Sentence】
    {sentence_text}

    【Triple】
    Subject Label: {subject_label}
    Predicate Label: {predicate_label}
    Object Label: {object_label}

    【Predicate Definition】
    {predicate_definition}
    """


# ── Logging ───────────────────────────────────────────────────────────────────

def setup_logging(log_dir: Path) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "gen_2hop_eval_prompts.log"
    logger = logging.getLogger()
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", "%Y-%m-%d %H:%M:%S")
    fh = logging.FileHandler(log_file, mode="a", encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)
    ch = logging.StreamHandler(sys.stdout)
    ch.setFormatter(fmt)
    logger.addHandler(ch)


# ── Core ──────────────────────────────────────────────────────────────────────

SKIP_DIRS = {"logs"}

def process_category(cat_input_dir: Path, cat_output_dir: Path) -> dict:
    """
    Generate prompts for all JSON files in one category directory.
    Returns stats dict.
    """
    cat_output_dir.mkdir(parents=True, exist_ok=True)
    template    = get_user_query_template()
    json_files  = sorted(cat_input_dir.glob("*.json"))

    stats = {
        "entities":       len(json_files),
        "total_prompts":  0,
        "empty_entities": 0,   # entities with 0 2-hop prompts
    }

    for filepath in json_files:
        try:
            with open(filepath, encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            logging.warning("Could not read %s: %s", filepath.name, e)
            continue

        # Output filename: Q3294_Clarity_2hop_eval_prompt.jsonl
        stem        = filepath.stem   # e.g. Q3294_Clarity_triple_sentence_match
        # Strip trailing _triple_sentence_match if present
        entity_stem = stem.replace("_triple_sentence_match", "")
        out_name    = f"{entity_stem}_2hop_eval_prompt.jsonl"
        out_path    = cat_output_dir / out_name

        prompts = []

        for record in data:
            sentence_index = record.get("sentence_index", "")
            sentence_text  = record.get("sentence", "")

            for triple in record.get("triples_2hop", []):
                subject_label  = triple.get("subject_label", "")
                predicate_label = triple.get("predicate_label", "")
                object_label   = triple.get("object_label", "")
                subject_id     = triple.get("subject_id", "")
                predicate_id   = triple.get("predicate_id", "")
                object_id      = triple.get("object_id", "")
                predicate_definition = triple.get("predicate_description") or "No definition provided."

                user_query = template.format(
                    sentence_text=sentence_text,
                    subject_label=subject_label,
                    predicate_label=predicate_label,
                    object_label=object_label,
                    predicate_definition=predicate_definition,
                )

                prompts.append({
                    "sentence_index": sentence_index,
                    "subject_id":     subject_id,
                    "predicate_id":   predicate_id,
                    "object_id":      object_id,
                    "user_query":     user_query,
                })

        with open(out_path, "w", encoding="utf-8") as f:
            for prompt in prompts:
                f.write(json.dumps(prompt, ensure_ascii=False) + "\n")

        stats["total_prompts"] += len(prompts)
        if len(prompts) == 0:
            stats["empty_entities"] += 1

    return stats


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input_dir",  required=True,
                        help="Path to ts_data_2hop/")
    parser.add_argument("--output_dir", required=True,
                        help="Path to eval_prompt_2hop/")
    parser.add_argument("--categories", nargs="+", default=None,
                        help="Categories to process (e.g. album human). "
                             "If omitted, all subdirectories are processed.")
    args = parser.parse_args()

    input_dir  = Path(args.input_dir)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    setup_logging(output_dir / "logs")

    if args.categories:
        categories = args.categories
    else:
        categories = sorted([
            d.name for d in input_dir.iterdir()
            if d.is_dir() and d.name not in SKIP_DIRS
        ])
    logging.info("Categories to process: %s", categories)

    all_stats = {}

    for category in categories:
        cat_input_dir  = input_dir  / category
        cat_output_dir = output_dir / category

        if not cat_input_dir.exists():
            logging.warning("Category directory not found: %s, skipping.", cat_input_dir)
            continue

        logging.info("=== Processing category: %s ===", category)
        stats = process_category(cat_input_dir, cat_output_dir)
        all_stats[category] = stats
        logging.info(
            "  entities: %d | prompts: %d | empty entities: %d",
            stats["entities"], stats["total_prompts"], stats["empty_entities"]
        )

    # Summary
    logging.info("=" * 60)
    logging.info("SUMMARY")
    logging.info("=" * 60)
    total_prompts  = 0
    total_entities = 0
    total_empty    = 0
    for cat, s in all_stats.items():
        logging.info(
            "  %-20s entities: %d | prompts: %d | empty: %d",
            cat, s["entities"], s["total_prompts"], s["empty_entities"]
        )
        total_prompts  += s["total_prompts"]
        total_entities += s["entities"]
        total_empty    += s["empty_entities"]
    logging.info("  %-20s entities: %d | prompts: %d | empty: %d",
                 "TOTAL", total_entities, total_prompts, total_empty)
    logging.info("Done.")


if __name__ == "__main__":
    main()