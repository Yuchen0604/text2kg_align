#!/usr/bin/env python3
"""
Usage examples

Windows PowerShell
python .\text-pipeline-v2-step1.py run --entities .\entity_list_10_categories.json --out-root .\data_ten_categories --sleep 10
python .\text-pipeline-v2-step1.py single --wikidata-id Q7259 --out-dir .\Q7259 --entity-name "Ada Lovelace"

Linux 或 macOS
python ./text-pipeline-v2-step1.py run --entities ./entity_list_10_categories.json --out-root ./data_ten_categories --sleep 10
python ./text-pipeline-v2-step1.py single --wikidata-id Q7259 --out-dir ./Q7259 --entity-name "Ada Lovelace"
"""

from __future__ import annotations
import json
import sys
import time
import argparse
import logging
from pathlib import Path
import requests
from urllib3.util.retry import Retry
from requests.adapters import HTTPAdapter

_SESSION = requests.Session()
_SESSION.headers.update({
    "User-Agent": "Text2KG-DB/1.0 (+contact@example.com)"
})

retry = Retry(
    total=5,
    backoff_factor=0.6,
    status_forcelist=[403, 408, 429, 500, 502, 503, 504],
    allowed_methods=["GET"],
    raise_on_status=False
)
adapter = HTTPAdapter(max_retries=retry)
_SESSION.mount("https://", adapter)
_SESSION.mount("http://", adapter)

from V3.src.doc.Wikipedia_Pipeline_V2 import (
    get_wikipedia_content,
    remove_undesired_sections,
    remove_all_headers,
    split_text_to_json_chunks,
    generate_coref_prompt,
)

def setup_root_logging(log_path: Path) -> None:
    logger = logging.getLogger()
    if logger.handlers:
        return
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logger.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", "%Y-%m-%d %H:%M:%S")
    fh = logging.FileHandler(log_path, mode="a", encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)
    ch = logging.StreamHandler(sys.stdout)
    ch.setFormatter(fmt)
    logger.addHandler(ch)

def run_pipeline(wikidata_id: str, output_dir: Path, sleep_s: float = 0.0, entity_name: str | None = None) -> None:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    logging.info("=" * 20 + f" PIPELINE START {wikidata_id} " + "=" * 20)

    if sleep_s > 0:
        time.sleep(sleep_s)

    try:
        logging.info("=" * 10 + " STEP 1 Downloading Wikipedia content " + "=" * 10)
        raw_txt_path = output_dir / f"{wikidata_id}_wikipedia.txt"
        content = get_wikipedia_content(wikidata_id, output_dir)
        if not content:
            logging.warning("No content retrieved Skipping this entity")
            return
        logging.info("Content downloaded to %s", str(raw_txt_path))

        logging.info("=" * 10 + " STEP 2 Removing undesired sections " + "=" * 10)
        no_section_path = output_dir / f"{wikidata_id}_wikipedia_nosection.txt"
        remove_undesired_sections(input_path=raw_txt_path, output_path=no_section_path)
        logging.info("Undesired sections removed Saved to %s", str(no_section_path))

        logging.info("=" * 10 + " STEP 3 Removing headers " + "=" * 10)
        clean_txt_path = output_dir / f"{wikidata_id}_wikipedia_cleaned.txt"
        remove_all_headers(input_path=no_section_path, output_path=clean_txt_path)
        logging.info("Headers removed Saved to %s", str(clean_txt_path))

        logging.info("=" * 10 + " STEP 4 Splitting into JSON chunks " + "=" * 10)
        chunk_json_path = output_dir / f"{wikidata_id}_wikipedia_chunks.json"
        split_text_to_json_chunks(input_path=clean_txt_path, output_path=chunk_json_path)
        logging.info("Content split into chunks Saved to %s", str(chunk_json_path))

        logging.info("=" * 10 + " STEP 5 Generating coreference prompts " + "=" * 10)
        if entity_name:
            generate_coref_prompt(root_dir=output_dir, entity_name=entity_name, wikidata_id=wikidata_id)
        else:
            coref_root = output_dir.parent.parent if output_dir.parent.parent.exists() else output_dir
            logging.info("Coref prompt root dir set to %s", str(coref_root))
            generate_coref_prompt(root_dir=coref_root)
        logging.info("Coreference prompts generated")

    except Exception:
        logging.exception("Pipeline failed for %s due to error", wikidata_id)
    finally:
        logging.info("=" * 20 + f" PIPELINE END {wikidata_id} " + "=" * 20)

def load_entities(json_path: Path) -> list[dict]:
    with json_path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    return data if isinstance(data, list) else [data]

def cmd_run(args: argparse.Namespace) -> None:
    script_dir = Path(__file__).parent
    batch_log = Path(args.log) if args.log else script_dir / "logs" / "batch_text_pipeline.log"
    setup_root_logging(batch_log)

    entities = load_entities(Path(args.entities))
    for e in entities:
        wikidata_id = e.get("wikidata_id")
        if not wikidata_id:
            logging.warning("Skipping entry with missing wikidata_id %s", str(e))
            continue
        out_dir = Path(args.out_root) / wikidata_id / f"{wikidata_id}_text_output"
        out_dir.mkdir(parents=True, exist_ok=True)
        print(f"Processing Wikidata ID: {wikidata_id}")
        run_pipeline(wikidata_id, out_dir, sleep_s=args.sleep)
        print("********************************************")

def cmd_single(args: argparse.Namespace) -> None:
    script_dir = Path(__file__).parent
    batch_log = Path(args.log) if args.log else script_dir / "logs" / "batch_text_pipeline.log"
    setup_root_logging(batch_log)

    wikidata_id = args.wikidata_id
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"Processing Wikidata ID: {wikidata_id}")
    run_pipeline(wikidata_id, out_dir, sleep_s=args.sleep, entity_name=args.entity_name)

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="pipeline_cli",
        description="Wikipedia text processing pipeline CLI"
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    pr = sub.add_parser("run", help="Process a list of entities from JSON")
    pr.add_argument("--entities", type=Path, required=True, help="Path to entity list JSON")
    pr.add_argument("--out-root", type=Path, required=True, help="Root directory for outputs")
    pr.add_argument("--log", type=Path, default=None, help="Path for batch log file optional")
    pr.add_argument("--sleep", type=float, default=0.0, help="Sleep seconds between entities optional")
    pr.set_defaults(func=cmd_run)

    ps = sub.add_parser("single", help="Process a single entity")
    ps.add_argument("--wikidata-id", required=True, help="Wikidata QID such as Q7259")
    ps.add_argument("--out-dir", type=Path, required=True, help="Output directory for this entity")
    ps.add_argument("--entity-name", default=None, help="Entity name used to build coreference prompts optional")
    ps.add_argument("--log", type=Path, default=None, help="Path for batch log file optional")
    ps.add_argument("--sleep", type=float, default=0.0, help="Sleep seconds optional")
    ps.set_defaults(func=cmd_single)

    return p

def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)

if __name__ == "__main__":
    main()
