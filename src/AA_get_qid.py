#!/usr/bin/env python3
"""
用法

Windows PowerShell
python .\src\AA_get_qid.py --categories .\categories.json --limit 400 --timeout 150

Linux 或 macOS
python ./wikidata_fetch_instances.py --categories ./categories.json --limit 50 --timeout 20
"""

from __future__ import annotations
import argparse
import json
import logging
import time
import re
from pathlib import Path
from typing import Dict, List, Tuple, Optional
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

WIKIDATA_SPARQL = "https://query.wikidata.org/sparql"

# 用于识别“非自然语言”的标签 如 Q76 Q12345
QID_LIKE = re.compile(r"^Q\d+$")

# ===== Logging =====
def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )

# ===== HTTP Session =====
def build_session() -> requests.Session:
    sess = requests.Session()
    sess.headers.update({
        "User-Agent": "Text2KG-DB/1.0 (yuchen.zhou@tum.de)",
        "Accept": "application/sparql-results+json"
    })
    retry = Retry(
        total=5,
        backoff_factor=0.6,
        status_forcelist=[403, 408, 429, 500, 502, 503, 504],
        allowed_methods=["GET", "POST"],
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry)
    sess.mount("https://", adapter)
    sess.mount("http://", adapter)
    return sess

# ===== SPARQL =====
def build_query(category_qid: str, limit: int) -> str:
    return f"""
SELECT ?entity ?entityLabel WHERE {{
  ?entity wdt:P31 wd:{category_qid} .
  SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }}
}}
LIMIT {limit}
""".strip()

def extract_qid_from_uri(uri: str) -> str:
    return uri.rsplit("/", 1)[-1]

def fetch_instances_for_category(session: requests.Session, qid: str, limit: int, timeout: float) -> List[Tuple[str, str]]:
    """返回 [(wikidata_id, name)] 列表，name 可能为空或为 QID 形式"""
    q = build_query(qid, limit)
    r = session.get(WIKIDATA_SPARQL, params={"query": q}, timeout=timeout)
    r.raise_for_status()
    data = r.json()
    rows = data.get("results", {}).get("bindings", [])
    out: List[Tuple[str, str]] = []
    for b in rows:
        uri = b["entity"]["value"]
        label = b.get("entityLabel", {}).get("value", "")
        out.append((extract_qid_from_uri(uri), label))
    return out

# ===== IO =====
def load_categories(path: Path) -> List[Dict[str, str]]:
    items = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(items, dict):
        items = [items]
    return items

def save_entity_list(path: Path, entities: List[Dict]) -> None:
    path.write_text(json.dumps(entities, ensure_ascii=False, indent=2), encoding="utf-8")

# ===== Main =====
def main() -> None:
    setup_logging()
    parser = argparse.ArgumentParser(description="Fetch instances for category QIDs and save entity_list.json")
    parser.add_argument("--categories", type=Path, required=True, help="Path to categories.json")
    parser.add_argument("--limit", type=int, default=100, help="Max instances per category default 100")
    parser.add_argument("--timeout", type=float, default=20.0, help="Per category request timeout seconds")
    args = parser.parse_args()

    categories_path = args.categories.resolve()
    out_dir = categories_path.parent
    out_file = out_dir / "entity_list.json"

    logging.info("=" * 20 + " START FETCH " + "=" * 20)
    logging.info("Loading categories from %s", str(categories_path))
    cats = load_categories(categories_path)

    session = build_session()

    # 收集并去重 wid -> 结构体
    all_entities: Dict[str, Dict] = {}

    skipped_timeouts: List[str] = []
    failed_errors: List[str] = []
    skipped_label_like: List[str] = []  # 因 entityLabel 形如 Q12345 被跳过的实体

    for idx, c in enumerate(cats):
        label = c.get("label")
        qid = c.get("qid")
        domain = c.get("domain")
        if not label or not qid:
            logging.warning("Skip invalid category item %s", c)
            continue

        logging.info("-" * 10 + f" CATEGORY {idx+1}/{len(cats)} {label} ({qid}) " + "-" * 10)
        try:
            start = time.monotonic()
            pairs = fetch_instances_for_category(session, qid, args.limit, timeout=args.timeout)
            elapsed = time.monotonic() - start
            logging.info("Fetched %d raw entities in %.2fs", len(pairs), elapsed)
        except requests.exceptions.Timeout:
            logging.warning("TIMEOUT for category %s (%s) after %.1fs skip", label, qid, args.timeout)
            skipped_timeouts.append(f"{label}({qid})")
            continue
        except Exception:
            logging.exception("ERROR for category %s (%s)", label, qid)
            failed_errors.append(f"{label}({qid})")
            continue

        # 过滤掉 entityLabel 为 Q{number} 的项 并记录 WARNING
        # filtered_pairs: List[Tuple[str, str]] = []
        # for wid, name in pairs:
        #    if QID_LIKE.fullmatch(name or ""):
        #        logging.warning("Skip entity due to QID-like label: wid=%s label=%s category=%s(%s)", wid, name, label, qid)
        #        skipped_label_like.append(wid)
        #        continue
        #    filtered_pairs.append((wid, name))
        
        # no filter
        filtered_pairs = pairs

        if filtered_pairs:
            names_preview = ", ".join([nm for _, nm in filtered_pairs if nm])[:500]
            if names_preview:
                logging.info("Entities (filtered): %s", names_preview)

        for wid, name in filtered_pairs:
            if wid not in all_entities:
                all_entities[wid] = {
                    "wikidata_id": wid,
                    "name": name,
                    "categories": [{"qid": qid, "label": label, "domain": domain}],
                    "primary_category_index": idx,      # 用于分组排序
                    "primary_category_label": label
                }
            else:
                all_entities[wid].setdefault("categories", []).append(
                    {"qid": qid, "label": label, "domain": domain}
                )

        logging.info("Accumulated entities so far %d", len(all_entities))

    # 生成列表并按分组排序
    entities_list = list(all_entities.values())
    entities_list.sort(key=lambda x: (x.get("primary_category_index", 10**9), x.get("name", "")))

    # 去掉内部辅助键
    for e in entities_list:
        e.pop("primary_category_index", None)
        e.pop("primary_category_label", None)

    save_entity_list(out_file, entities_list)

    # 汇总日志
    logging.info("=" * 20 + " SUMMARY " + "=" * 20)
    logging.info("Total unique entities %d saved to %s", len(entities_list), str(out_file))
    if skipped_label_like:
        # 去重并汇报
        uniq = sorted(set(skipped_label_like))
        logging.warning("SKIPPED due to QID-like labels (%d): %s", len(uniq), ", ".join(uniq))
    if skipped_timeouts:
        logging.warning("TIMED OUT CATEGORIES: %s", ", ".join(skipped_timeouts))
    if failed_errors:
        logging.error("FAILED CATEGORIES: %s", ", ".join(failed_errors))
    if not skipped_timeouts and not failed_errors and not skipped_label_like:
        logging.info("All categories fetched successfully")

    logging.info("=" * 20 + " END FETCH " + "=" * 20)

if __name__ == "__main__":
    main()
