#!/usr/bin/env python3
"""
文件名
  triples_enrich_predicate_description.py

功能
  在“过滤谓词”步骤之后运行
  遍历 data 目录中的每个 {QID}_triples_filtered_manual.json
  对文件内出现的每个 predicate_id（如 P571）用 SPARQL 查询英文描述
  将结果回填到每条 triple，新增字段：predicate_description
  并覆盖保存原文件

日志
  与 data 同级的 logs 目录
  logs/triples_predicate_description.log

用法示例
  Windows PowerShell
    python .\src\AD_triples_pred.py --data-dir .\data-3 --timeout 20 --sleep 0.2

"""

from __future__ import annotations
import argparse
import json
import logging
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional
from SPARQLWrapper import SPARQLWrapper, JSON
import yaml

# -------------------- 全局配置 --------------------
def load_config(config_path: Path) -> dict:
    if not config_path.exists():
        logging.warning("配置文件缺失 使用默认空配置 %s", str(config_path))
        return {}
    with config_path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}

CONFIG = load_config(Path(__file__).parent.parent / "config.yaml")
project_config = CONFIG.get("project", {}) # 假设 project 键存在，否则返回空字典
USER_AGENT = project_config.get("user_agent")

ENDPOINT = "https://query.wikidata.org/sparql"

def setup_logging(data_dir: Path) -> None:
    """日志写到与 data 同级目录下的 logs 文件夹"""
    base_dir = data_dir.parent
    log_dir = base_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "triples_predicate_description.log"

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

    logging.info("日志输出：%s", str(log_file))

def build_single_query(pid: str) -> str:
    # 仅取英文描述
    return f"""
SELECT ?description WHERE {{
  wd:{pid} schema:description ?description .
  FILTER(LANG(?description) = "en")
}}
""".strip()

def fetch_predicate_description(endpoint: SPARQLWrapper, pid: str) -> Optional[str]:
    """查询单个 P 编号的英文描述。无则返回 None。"""
    endpoint.setQuery(build_single_query(pid))
    try:
        res = endpoint.query().convert()
    except Exception as e:
        # 让上层决定是否继续
        raise e

    bindings = res.get("results", {}).get("bindings", [])
    if not bindings:
        return None
    return bindings[0].get("description", {}).get("value")

def enrich_file(file_path: Path, endpoint: SPARQLWrapper, *, sleep_sec: float, timeout: int) -> None:
    """为一个 {QID}_triples_filtered_manual.json 文件添加 predicate_description 并覆盖保存"""
    try:
        triples = json.loads(file_path.read_text(encoding="utf-8"))
        if not isinstance(triples, list):
            logging.warning("文件结构非列表 跳过：%s", str(file_path))
            return
    except Exception:
        logging.exception("读取失败：%s", str(file_path))
        return

    # 收集唯一 predicate_id
    unique_pids = []
    seen = set()
    for t in triples:
        pid = t.get("predicate_id")
        if pid and pid not in seen:
            seen.add(pid)
            unique_pids.append(pid)

    if not unique_pids:
        logging.info("未发现谓词ID 跳过：%s", str(file_path))
        return

    # 查询并缓存
    cache: Dict[str, Optional[str]] = {}
    logging.info("开始查询 %d 个谓词描述 文件=%s", len(unique_pids), str(file_path))
    for i, pid in enumerate(unique_pids, 1):
        if pid in cache:
            continue
        try:
            desc = fetch_predicate_description(endpoint, pid)
            cache[pid] = desc
            if desc:
                logging.info("描述获取成功 %d/%d %s => %s", i, len(unique_pids), pid, desc)
            else:
                logging.warning("无英文描述 %d/%d %s", i, len(unique_pids), pid)
        except Exception as e:
            msg = str(e).lower()
            if "timeout" in msg or "timed out" in msg:
                logging.warning("查询超时 已跳过 %s", pid)
                cache[pid] = None
            else:
                logging.exception("查询失败 %s", pid)
                cache[pid] = None
        if i < len(unique_pids) and sleep_sec > 0:
            time.sleep(sleep_sec)

    # 写回每条 triple
    updated = 0
    for t in triples:
        pid = t.get("predicate_id")
        if not pid:
            continue
        t["predicate_description"] = cache.get(pid) or ""
        updated += 1

    # 覆盖保存
    try:
        file_path.write_text(json.dumps(triples, ensure_ascii=False, indent=2), encoding="utf-8")
        logging.info("已写回 %s 共更新 %d 条", str(file_path), updated)
    except Exception:
        logging.exception("写回失败：%s", str(file_path))

def process_data_dir(data_dir: Path, *, timeout: int, sleep_sec: float) -> None:
    """遍历 data 目录并处理所有 *_triples_filtered_manual.json"""
    data_dir = data_dir.resolve()
    if not data_dir.exists() or not data_dir.is_dir():
        logging.error("无效的 data 目录：%s", str(data_dir))
        return

    setup_logging(data_dir)

    files = list(data_dir.rglob("*_triples_filtered_manual.json"))
    if not files:
        logging.warning("未在 %s 下找到任何 *_triples_filtered_manual.json", str(data_dir))
        return

    # 初始化 SPARQL 会话
    endpoint = SPARQLWrapper(ENDPOINT, agent=USER_AGENT)
    try:
        endpoint.addCustomHttpHeader("User-Agent", USER_AGENT)
    except Exception:
        pass
    endpoint.setReturnFormat(JSON)
    endpoint.setTimeout(timeout)

    logging.info("发现 %d 个文件待处理", len(files))
    for idx, file_path in enumerate(files, 1):
        qid = file_path.stem.split("_")[0]
        logging.info("处理进度 %d/%d qid=%s 文件=%s", idx, len(files), qid, str(file_path))
        enrich_file(file_path, endpoint, sleep_sec=sleep_sec, timeout=timeout)

    logging.info("全部完成")

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Enrich triples with predicate descriptions via SPARQL")
    p.add_argument("--data-dir", type=Path, required=True, help="data 目录路径 形如 ./data")
    p.add_argument("--timeout", type=int, default=20, help="SPARQL 请求超时时间 秒")
    p.add_argument("--sleep", type=float, default=0.2, help="两次谓词查询之间的暂停 秒")
    return p

def main() -> None:
    args = build_parser().parse_args()
    process_data_dir(args.data_dir, timeout=args.timeout, sleep_sec=args.sleep)

if __name__ == "__main__":
    main()
