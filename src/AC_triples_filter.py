#!/usr/bin/env python3
"""
文件名
  triples_filter.py

用途
  递归处理 data 目录中的每个实体
  读取 {QID}_triples.json
  生成 {QID}_triples_filtered.json
  写实体级过滤日志到 entity_log 子目录
  将过滤统计写入 <base>/statistics/triple_statistics.csv

用法示例
   python .\src\AC_triples_filter.py --data-dir .\data-3

"""

from __future__ import annotations
import argparse
import json
import logging
import sys
from pathlib import Path
from typing import List, Dict, Tuple
from collections import Counter
import csv
import re

# ============== 全局过滤配置 ==============
FILTER = {
    "exclude_keywords": [
        "ID", "identifier", "entry", "code", "image", "logo", "media", "URL",
        "website", "coordinates", "audio", "tag", "Commons", "term", "Google",
        "URI", "Wikimedia", "WikiProject", "GitHub", "Facebook", "Twitter",
        "Instagram", "LinkedIn", "Reddit", "Pinterest", "YouTube", "username", "index", "handle", "uuid",
    ],
    "exclude_predicates": [
        "demonym", "exact match", "nighttime view", "3D model",
        "Dewey Decimal Classification"
    ],
    "exclude_predicate_ids": [
        "P4896", "P1036", "P1889", "P373", "P910", "P1213", "P213", "P898",
        "P1343", "P1559", "P734", "P735", "P2021", "P1477", "P3793", "P11924", "P13337", "P3761",
    ],
    # 追加对象端黑名单后缀或前缀规则
    "object_label_endswith": [".html"],
    "object_id_endswith": [".svg"],
    "object_label_prefix_q": True,   # 若对象标签以 "Q" 开头则过滤
}

# ============== 日志 ==============
def setup_logging(base_dir: Path) -> None:
    log_dir = base_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger()
    logger.setLevel(logging.INFO)
    logger.handlers.clear()

    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", "%Y-%m-%d %H:%M:%S")

    fh = logging.FileHandler(log_dir / "triples_postprocess.log", mode="a", encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    ch = logging.StreamHandler(sys.stdout)
    ch.setFormatter(fmt)
    logger.addHandler(ch)

    wfh = logging.FileHandler(log_dir / "triples_postprocess_warnings.log", mode="a", encoding="utf-8")
    wfh.setFormatter(fmt)
    wfh.setLevel(logging.WARNING)
    logger.addHandler(wfh)

    logging.info("日志目录 %s", str(log_dir))

# ============== 统计 CSV ==============
def update_statistics_csv(csv_path: Path, qid: str, subject_name: str,
                          predicates_before: int, triples_after: int, predicates_after: int) -> None:
    """
    将过滤阶段三项统计写入总表
    若 CSV 不存在则创建
    若找不到该 qid 则新增一行并写 WARNING
    """
    desired_order = [
        "qid", "subject_name", "total_raw", "total_kept",
        "predicates_before_filter", "triples_after_filter", "predicates_after_filter"
    ]

    rows: List[Dict[str, str]] = []
    existing_fields: List[str] = []
    if csv_path.exists():
        with csv_path.open("r", encoding="utf-8", newline="") as f:
            r = csv.DictReader(f)
            rows = list(r)
            existing_fields = list(r.fieldnames or [])

    final_fields: List[str] = []
    for k in desired_order:
        if k in existing_fields and k not in final_fields:
            final_fields.append(k)
    for k in desired_order:
        if k not in final_fields:
            final_fields.append(k)
    for k in existing_fields:
        if k not in final_fields:
            final_fields.append(k)

    target = None
    for row in rows:
        if row.get("qid") == qid:
            target = row
            break

    if target is None:
        logging.warning("统计 CSV 未找到 qid=%s 将新增一行", qid)
        target = {k: "" for k in final_fields}
        target["qid"] = qid
        target["subject_name"] = subject_name or "NONE"
        rows.append(target)

    target["subject_name"] = subject_name or target.get("subject_name") or "NONE"
    target["predicates_before_filter"] = str(predicates_before)
    target["triples_after_filter"] = str(triples_after)
    target["predicates_after_filter"] = str(predicates_after)

    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=final_fields)
        w.writeheader()
        for row in rows:
            for k in final_fields:
                row.setdefault(k, "")
            w.writerow(row)

# ============== 过滤核心 ==============
def should_filter(triple: Dict) -> Tuple[bool, str]:
    """
    返回 是否过滤 以及 原因字符串
    只在谓词与对象侧做启发式过滤
    """
    pid = triple.get("predicate_id")
    plabel_raw = triple.get("predicate_label") or ""
    plabel = plabel_raw.lower()
    oid = triple.get("object_id") or ""
    olabel = triple.get("object_label") or ""

    if pid in FILTER["exclude_predicate_ids"]:
        return True, f"predicate_id in blacklist: {pid}"


    if any(re.search(rf"\b{k.lower()}\b", plabel) for k in FILTER["exclude_keywords"]):
        return True, f"predicate_label contains keyword for '{plabel_raw}'"

    if plabel_raw in FILTER["exclude_predicates"]:
        return True, f"predicate_label exact match blacklist: '{plabel_raw}'"

    if any(oid.endswith(suf) for suf in FILTER["object_id_endswith"]):
        return True, f"object_id endswith blacklisted suffix: '{oid}'"

    if any(olabel.endswith(suf) for suf in FILTER["object_label_endswith"]):
        return True, f"object_label endswith blacklisted suffix: '{olabel}'"

    if FILTER["object_label_prefix_q"] and olabel.strip().startswith("Q"):
        return True, f"object_label startswith 'Q': '{olabel}'"

    return False, ""

def manual_filter_triples(entity_dir: Path, qid: str) -> Tuple[List[Dict], Dict[str, int], str]:
    """
    读取 <entity_dir>/<qid>_triples.json
    过滤并写入 <entity_dir>/<qid>_triples_filtered_manual.json
    写实体日志到 <entity_dir>/entity_log/<qid>_filter_log.txt
    返回 过滤后列表 与 统计字典 与 subject_name
    """
    input_file = entity_dir / f"{qid}_triples.json"
    output_file = entity_dir / f"{qid}_triples_filtered_manual.json"

    if not input_file.exists():
        logging.warning("缺少输入文件 跳过 qid=%s 路径=%s", qid, str(input_file))
        return [], {"total_before": 0, "total_after": 0,
                    "predicates_before": 0, "predicates_after": 0}, "NONE"

    with input_file.open("r", encoding="utf-8") as f:
        triples: List[Dict] = json.load(f)

    subject_name = "NONE"
    if triples:
        subject_name = (triples[0].get("subject_label") or "").strip() or "NONE"

    total_before = len(triples)
    unique_predicates_before = set((t.get("predicate_id"), t.get("predicate_label")) for t in triples)

    filtered_out_predicates = set()
    filtered: List[Dict] = []

    for t in triples:
        drop, reason = should_filter(t)
        if drop:
            filtered_out_predicates.add((t.get("predicate_id"), t.get("predicate_label")))
            logging.warning("过滤原因 qid=%s reason=%s triple=%s", qid, reason, json.dumps({
                "subject_label": t.get("subject_label"),
                "predicate_label": t.get("predicate_label"),
                "object_label": t.get("object_label")
            }, ensure_ascii=False))
            continue
        filtered.append(t)

    total_after = len(filtered)
    unique_predicates_after = set((t.get("predicate_id"), t.get("predicate_label")) for t in filtered)
    predicate_counter = Counter((t.get("predicate_id"), t.get("predicate_label")) for t in filtered)

    with output_file.open("w", encoding="utf-8") as f:
        json.dump(filtered, f, ensure_ascii=False, indent=2)

    entity_log_dir = entity_dir / "entity_log"
    entity_log_dir.mkdir(parents=True, exist_ok=True)
    log_file = entity_log_dir / f"{qid}_filter_log.txt"
    with log_file.open("w", encoding="utf-8") as log:
        log.write(f"Total triples before filtering: {total_before}\n")
        log.write(f"Total predicates before filtering: {len(unique_predicates_before)}\n")
        log.write(f"Total triples after filtering: {total_after}\n")
        log.write(f"Total predicates after filtering: {len(unique_predicates_after)}\n")
        log.write(f"Total predicates filtered out: {len(filtered_out_predicates)}\n\n")
        log.write("\nKept predicates (ID, label, count):\n")
        for (pid, lbl), count in predicate_counter.most_common():
            log.write(f"{pid}: {lbl} ({count})\n")
        log.write("\n\nFiltered predicates (ID and label):\n")
        for pid, lbl in sorted(filtered_out_predicates):
            log.write(f"{pid}: {lbl}\n")

    if total_after == 0:
        logging.warning("实体 %s 过滤后保留 0 条三元组", qid)
    else:
        logging.info("过滤完成 qid=%s 输出=%s", qid, str(output_file))

    stats = {
        "total_before": total_before,
        "total_after": total_after,
        "predicates_before": len(unique_predicates_before),
        "predicates_after": len(unique_predicates_after),
    }
    return filtered, stats, subject_name

# ============== 主流程 ==============
def process_data_dir(data_dir: Path) -> None:
    data_dir = data_dir.resolve()
    if not data_dir.exists() or not data_dir.is_dir():
        logging.error("无效的数据目录 %s", str(data_dir))
        return

    base_dir = data_dir.parent
    setup_logging(base_dir)

    stats_dir = base_dir / "statistics"
    stats_dir.mkdir(parents=True, exist_ok=True)
    stats_csv = stats_dir / "triple_statistics.csv"

    triple_files = list(data_dir.rglob("*_triples.json"))
    if not triple_files:
        logging.warning("未在 %s 下找到任何 *_triples.json", str(data_dir))
        return

    logging.info("发现 %d 个实体待过滤", len(triple_files))

    for idx, triples_path in enumerate(triple_files, 1):
        entity_dir = triples_path.parent
        qid = triples_path.stem.split("_")[0]

        logging.info("过滤进度 %d/%d qid=%s 目录=%s", idx, len(triple_files), qid, str(entity_dir))

        filtered, stats, subject_name = manual_filter_triples(entity_dir, qid)

        update_statistics_csv(
            stats_csv,
            qid=qid,
            subject_name=subject_name,
            predicates_before=stats["predicates_before"],
            triples_after=stats["total_after"],
            predicates_after=stats["predicates_after"],
        )

    logging.info("过滤阶段完成")

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Filter Wikidata triples in a data folder")
    p.add_argument("--data-dir", type=Path, required=True, help="data 目录路径 形如 ./data")
    return p

def main() -> None:
    args = build_parser().parse_args()
    process_data_dir(args.data_dir)

if __name__ == "__main__":
    main()
