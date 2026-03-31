#!/usr/bin/env python3
"""
文件名
  triples_to_sentences_rult_based.py

用途
  递归处理 data 目录中的每个实体
  读取 {QID}_triples_filtered_manual.json
  生成 {QID}_triple_sentences.json
  并将句子数量写入 <base>/statistics/triple_statistics.csv 的
  triple_sentence_rule_based_number 列

日志
  所有运行信息统一写入 data/logs/triples_convert_to_sentences_rule_based.log

用法示例
  Windows PowerShell
    python .\triples_to_sentences_rule_based.py --data-dir .\data_filter_predicate
  Linux 或 macOS
    python ./triples_to_sentences_rult_based.py --data-dir ./data
"""

from __future__ import annotations
import argparse
import json
import logging
import sys
from pathlib import Path
from typing import List, Dict
import csv

# ============== 日志 ==============
def setup_logging(data_dir: Path) -> None:
    log_dir = data_dir.parent / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)

    log_file = log_dir / "triples_convert_to_sentences_rule_based.log"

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

    logging.info("日志文件写入 %s", str(log_file))

# ============== 统计 CSV 更新 ==============
def update_statistics_csv_for_sentences(csv_path: Path, qid: str, subject_name: str, sentence_count: int) -> None:
    desired_order = [
        "qid", "subject_name", "total_raw", "total_kept",
        "predicates_before_filter", "triples_after_filter", "predicates_after_filter",
        "triple_sentence_rule_based_number"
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
    target["triple_sentence_rule_based_number"] = str(sentence_count)

    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=final_fields)
        w.writeheader()
        for row in rows:
            for k in final_fields:
                row.setdefault(k, "")
            w.writerow(row)

# ============== 转句子模板 ==============
PREDICATE_TEMPLATE_MAP = {
    "instance of": "passive",
    "part of": "passive",
    "capital": "natural_approx",
    "continent": "default",
    "country": "inverse",
    "geography of topic": "natural_approx",
    "mass": "natural_approx",
    "orbital period": "natural_approx",
    "discovered by": "inverse",
    "located in": "inverse",
    "named after": "inverse",
    "has characteristic": "simple",
    "doctoral student": "inverse",
    "nominated for": "passive",
    "student": "inverse",
    "mother": "inverse",
    "spouse": "inverse",
    "doctoral advisor": "inverse",
    "father": "inverse",
    "participant in": "simple",
    "described by source": "passive",
    "member of": "passive",
}

def triple_to_sentence(subject: str, predicate: str, obj: str) -> str:
    predicate_lc = (predicate or "").lower()
    style = PREDICATE_TEMPLATE_MAP.get(predicate_lc, "default")

    if style == "default":
        return f"{subject} has {predicate} {obj}."
    elif style == "passive":
        return f"{subject} is {predicate} of {obj}."
    elif style == "inverse":
        return f"{obj} is the {predicate} of {subject}."
    elif style == "simple":
        return f"{subject} {predicate} {obj}."
    elif style == "natural_approx":
        return f"The {predicate} of {subject} is {obj}."
    else:
        return f"{subject} has {predicate} {obj}."

# ============== 转句子 ==============
def convert_triples_to_sentences(entity_dir: Path, qid: str, stats_csv: Path) -> Path:
    input_file = entity_dir / f"{qid}_triples_filtered_manual.json"
    output_file = entity_dir / f"{qid}_triple_sentences.json"

    if not input_file.exists():
        logging.warning("缺少过滤后的输入 无法转句子 qid=%s 路径=%s", qid, str(input_file))
        return output_file

    with input_file.open("r", encoding="utf-8") as f:
        triples: List[Dict] = json.load(f)

    subject_name = "NONE"
    if triples:
        subject_name = (triples[0].get("subject_label") or "").strip() or "NONE"

    output = []
    for i, t in enumerate(triples):
        sentence = triple_to_sentence(
            t.get("subject_label", ""),
            t.get("predicate_label", ""),
            t.get("object_label", "")
        )
        output.append({
            "triple_index": i,
            "subject_id": t.get("subject_id"),
            "predicate_id": t.get("predicate_id"),
            "object_id": t.get("object_id"),
            "subject_label": t.get("subject_label"),
            "predicate_label": t.get("predicate_label"),
            "object_label": t.get("object_label"),
            "predicate_description": t.get("predicate_description", ""),
            "sentence_rule_based": sentence
        })

    with output_file.open("w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    count = len(output)
    logging.info("转句子完成 qid=%s 输出=%s 共 %d 条", qid, str(output_file), count)

    update_statistics_csv_for_sentences(stats_csv, qid, subject_name, count)

    return output_file

# ============== 主流程 ==============
def process_data_dir(data_dir: Path) -> None:
    data_dir = data_dir.resolve()
    if not data_dir.exists() or not data_dir.is_dir():
        logging.error("无效的数据目录 %s", str(data_dir))
        return

    setup_logging(data_dir)

    base_dir = data_dir.parent
    stats_dir = base_dir / "statistics"
    stats_dir.mkdir(parents=True, exist_ok=True)
    stats_csv = stats_dir / "triple_statistics.csv"

    triple_files = list(data_dir.rglob("*_triples_filtered_manual.json"))
    if not triple_files:
        logging.warning("未在 %s 下找到任何 *_triples_filtered_manual.json", str(data_dir))
        return

    logging.info("发现 %d 个实体待转句子", len(triple_files))

    for idx, filtered_path in enumerate(triple_files, 1):
        entity_dir = filtered_path.parent
        qid = filtered_path.stem.split("_")[0]

        logging.info("转句子进度 %d/%d qid=%s 目录=%s", idx, len(triple_files), qid, str(entity_dir))
        convert_triples_to_sentences(entity_dir, qid, stats_csv)

    logging.info("转句子阶段完成")

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Convert filtered Wikidata triples to sentences in a data folder")
    p.add_argument("--data-dir", type=Path, required=True, help="data 目录路径 形如 ./data")
    return p

def main() -> None:
    args = build_parser().parse_args()
    process_data_dir(args.data_dir)

if __name__ == "__main__":
    main()
