#!/usr/bin/env python3
"""
pipeline_utils.py

用途
  统一配置加载
  统一日志
  统一目录组织
  稳健的 JSON 与 CSV 写入
  HTTP 与 SPARQL 会话构造

用法示例
  from pipeline_utils import (
      load_config, resolve_base_dirs, setup_logging,
      read_json, write_json, append_csv_rows, upsert_csv_row,
      ensure_dir, atomic_write_text, build_requests_session,
      build_sparql, gen_run_id
  )
"""

from __future__ import annotations
import os
import sys
import json
import csv
import shutil
import tempfile
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Iterable, Tuple

# 可选依赖 若仅跑 HTTP 留空 SPARQL
try:
    from SPARQLWrapper import SPARQLWrapper, JSON as SPARQL_JSON
except Exception:
    SPARQLWrapper = None
    SPARQL_JSON = None

# ---------- 配置 ----------
def load_config(config_path: Optional[Path]) -> Dict[str, Any]:
    """加载 YAML 或 JSON 配置 文件不存在则返回默认空配置"""
    import yaml  # 需要安装 pyyaml
    if not config_path:
        return {}
    p = Path(config_path)
    if not p.exists():
        return {}
    with p.open("r", encoding="utf-8") as f:
        if p.suffix.lower() in {".yml", ".yaml"}:
            return yaml.safe_load(f) or {}
        return json.load(f) or {}

# ---------- 目录 ----------
def resolve_base_dirs(base_dir: Path, data_dir_name: str = "data", logs_dir_name: str = "logs",
                      stats_dir_name: str = "statistics", runs_dir_name: str = "runs") -> Dict[str, Path]:
    base = base_dir.resolve()
    data = base / data_dir_name
    logs = base / logs_dir_name
    stats = base / stats_dir_name
    runs = base / runs_dir_name
    for d in [data, logs, stats, runs]:
        d.mkdir(parents=True, exist_ok=True)
    return {"base": base, "data": data, "logs": logs, "stats": stats, "runs": runs}

def ensure_dir(p: Path) -> None:
    p.mkdir(parents=True, exist_ok=True)

# ---------- 日志 ----------
def setup_logging(log_dir: Path, level: str = "INFO",
                  split_warning_file: bool = True,
                  main_log_name: str = "pipeline.log",
                  warn_log_name: str = "pipeline_warnings.log") -> None:
    logger = logging.getLogger()
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    logger.handlers.clear()

    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", "%Y-%m-%d %H:%M:%S")

    main_log = log_dir / main_log_name
    fh = logging.FileHandler(main_log, mode="a", encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    ch = logging.StreamHandler(sys.stdout)
    ch.setFormatter(fmt)
    logger.addHandler(ch)

    if split_warning_file:
        warn_log = log_dir / warn_log_name
        wfh = logging.FileHandler(warn_log, mode="a", encoding="utf-8")
        wfh.setFormatter(fmt)
        wfh.setLevel(logging.WARNING)
        logger.addHandler(wfh)

    logging.info("日志目录 %s", str(log_dir))

def gen_run_id() -> str:
    from datetime import datetime
    return datetime.now().strftime("%Y%m%d_%H%M%S")

# ---------- 文件写入 原子化 ----------
def atomic_write_text(path: Path, text: str) -> None:
    ensure_dir(path.parent)
    with tempfile.NamedTemporaryFile("w", delete=False, encoding="utf-8", dir=str(path.parent)) as tmp:
        tmp.write(text)
        tmp_path = Path(tmp.name)
    tmp_path.replace(path)

def write_json(path: Path, obj: Any, *, indent: int = 2) -> None:
    atomic_write_text(path, json.dumps(obj, ensure_ascii=False, indent=indent))

def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))

# ---------- CSV 追加 与 upsert ----------
def append_csv_rows(path: Path, rows: Iterable[Iterable[Any]], header: Optional[List[str]] = None) -> None:
    write_header = not path.exists()
    ensure_dir(path.parent)
    with path.open("a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if write_header and header:
            w.writerow(header)
        for r in rows:
            w.writerow(list(r))

def upsert_csv_row(path: Path, key_field: str, row: Dict[str, Any], field_order: List[str]) -> None:
    ensure_dir(path.parent)
    rows: List[Dict[str, Any]] = []
    fields: List[str] = field_order[:]

    if path.exists():
        with path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            rows = list(reader)
            for fz in reader.fieldnames or []:
                if fz not in fields:
                    fields.append(fz)

    target = None
    for r in rows:
        if r.get(key_field) == str(row.get(key_field)):
            target = r
            break

    if target is None:
        target = {k: "" for k in fields}
        rows.append(target)

    for k, v in row.items():
        if k not in fields:
            fields.append(k)
        target[k] = str(v)

    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            for k in fields:
                r.setdefault(k, "")
            w.writerow(r)

# ---------- HTTP 与 SPARQL 会话 ----------
def build_requests_session(user_agent: str, retry_cfg: Dict[str, Any]) -> "requests.Session":
    import requests
    from requests.adapters import HTTPAdapter
    from urllib3.util.retry import Retry

    sess = requests.Session()
    sess.headers.update({"User-Agent": user_agent, "Accept": "*/*"})

    retry = Retry(
        total=retry_cfg.get("total", 5),
        backoff_factor=retry_cfg.get("backoff_factor", 0.5),
        status_forcelist=retry_cfg.get("status_forcelist", [429, 500, 502, 503, 504]),
        allowed_methods=retry_cfg.get("allowed_methods", frozenset(["GET", "POST"])),
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry)
    sess.mount("https://", adapter)
    sess.mount("http://", adapter)
    return sess

def build_sparql(endpoint: str, user_agent: str, timeout: int):
    if SPARQLWrapper is None:
        raise RuntimeError("未安装 SPARQLWrapper 请先 pip install SPARQLWrapper")
    sp = SPARQLWrapper(endpoint, agent=user_agent)
    try:
        sp.addCustomHttpHeader("User-Agent", user_agent)
    except Exception:
        pass
    sp.setReturnFormat(SPARQL_JSON)
    sp.setTimeout(timeout)
    return sp
