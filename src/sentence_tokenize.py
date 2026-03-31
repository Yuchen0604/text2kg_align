#!/usr/bin/env python3
"""
Usage:
python sentence_tokenize.py --data ./data --stats ./statistics/sentence_statistics.csv

功能:
1. 遍历 data 目录, 查找 *_coref_result.jsonl
2. 对每个 chunk 的 resolved 文本做句子切分 (nltk.sent_tokenize)
3. 输出 *_sentences.json (chunk_index, sentence_index, sentence)
4. 全局日志记录到 logs/sentence_tokenize.log
5. 统计信息写入 statistics.csv (chunks 数量, sentences 数量)
"""

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import List, Dict
from nltk.tokenize import sent_tokenize
import csv

# ============ Logging ============
def setup_logging(log_dir: Path) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "sentence_tokenize.log"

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

    logging.info("日志写入 %s", str(log_file))

# ============ Core ============
def tokenize_and_save(file: Path) -> Dict:
    wid = file.name.split("_")[0]
    logging.info("处理实体 %s 文件 %s", wid, file.name)

    try:
        with file.open("r", encoding="utf-8") as f:
            lines = [json.loads(line) for line in f]

        out_sentences: List[Dict] = []
        total_sent = 0

        for entry in lines:
            chunk_index = entry.get("chunk_index")
            resolved = (entry.get("resolved") or "").strip()
            if not resolved:
                continue
            sentences = sent_tokenize(resolved)  # NLTK 分句
            for i, s in enumerate(sentences):
                out_sentences.append({
                    "chunk_index": chunk_index,
                    "sentence_index": f"{chunk_index}_{i}",
                    "sentence": s.strip()
                })
            total_sent += len(sentences)

        out_file = file.with_name(f"{wid}_sentences.json")
        out_file.write_text(json.dumps(out_sentences, ensure_ascii=False, indent=2), encoding="utf-8")

        logging.info("完成实体 %s: %d 个 chunk 共 %d 句", wid, len(lines), total_sent)

        return {
            "wikidata_id": wid,
            "chunks": len(lines),
            "sentences": total_sent
        }

    except Exception as e:
        logging.error("处理 %s 失败: %s", file, e)
        return {
            "wikidata_id": wid,
            "chunks": 0,
            "sentences": 0
        }

# ============ CSV ============
def append_stats(csv_path: Path, rows: List[Dict]) -> None:
    write_header = not csv_path.exists()
    with csv_path.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["wikidata_id", "chunks", "sentences"])
        if write_header:
            w.writeheader()
        w.writerows(rows)

# ============ CLI ============
def main():
    parser = argparse.ArgumentParser(description="Sentence tokenization after coreference resolution")
    parser.add_argument("--data", type=Path, required=True, help="data 目录")
    parser.add_argument("--stats", type=Path, required=True, help="statistics.csv 输出路径")
    args = parser.parse_args()

    logs_dir = args.data.parent / "logs"
    setup_logging(logs_dir)

    files = list(args.data.rglob("*_coref_result.jsonl"))
    logging.info("在 %s 下找到 %d 个实体", args.data, len(files))

    stats_rows = []
    for i, file in enumerate(files, 1):
        logging.info("进度 %d/%d", i, len(files))
        result = tokenize_and_save(file)
        stats_rows.append(result)

    append_stats(args.stats, stats_rows)
    logging.info("统计已写入 %s", args.stats)

if __name__ == "__main__":
    main()
