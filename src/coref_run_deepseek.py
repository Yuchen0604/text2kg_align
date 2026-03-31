#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
核心指代消解 批量执行器（DeepSeek 版）

功能
  - 递归扫描 data 目录中的 *_coref_prompt.json
  - 对每条 prompt 调用 call_deepseek
  - 结果以 JSON Lines 形式追加写入 *_coref_result.jsonl
  - 全局日志写入与 data 同级的 logs 目录
  - 实体级日志写入每个实体目录的 entity_log/coref.log
  - 已写入的 index 会跳过 方便断点续跑

用法
  Windows PowerShell
    python .\coref_run_deepseek.py --data-dir .\data --sleep 0.5 --call-timeout 30

  Linux / macOS
    python ./coref_run_deepseek.py --data-dir ./data --sleep 0.5 --call-timeout 30
"""

from __future__ import annotations
import argparse
import json
import logging
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Optional, Set, Tuple
from Call_DeepSeek import call_deepseek



SYSTEM_PROMPT = (
    "You are a coreference resolver.\n\n"
    "Your task is to replace all pronouns and ambiguous references in a paragraph with their corresponding full entity names. "
    "Do not alter the content, structure, or wording of the original paragraph in any other way.\n\n"
    "Do not introduce any explanations or additional output — return only the resolved paragraph text, exactly as it should appear."
)

GLOBAL_LOG_NAME = "coref_run.log"
WARN_LOG_NAME = "coref_run_warnings.log"
ENTITY_LOG_FILE = "coref.log"


# ----------------- 日志与工具 -----------------
def setup_global_logging(data_dir: Path) -> None:
    base_dir = data_dir.parent
    logs_dir = base_dir / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger()
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", "%Y-%m-%d %H:%M:%S")

    fh = logging.FileHandler(logs_dir / GLOBAL_LOG_NAME, mode="a", encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    ch = logging.StreamHandler(sys.stdout)
    ch.setFormatter(fmt)
    logger.addHandler(ch)

    wfh = logging.FileHandler(logs_dir / WARN_LOG_NAME, mode="a", encoding="utf-8")
    wfh.setFormatter(fmt)
    wfh.setLevel(logging.WARNING)
    logger.addHandler(wfh)

    logging.info("全局日志：%s", str(logs_dir / GLOBAL_LOG_NAME))


def ensure_parent(p: Path) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)


def append_entity_log(entity_dir: Path, line: str) -> None:
    log_dir = entity_dir / "entity_log"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / ENTITY_LOG_FILE
    with log_path.open("a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {line}\n")


def load_done_indices(result_path: Path) -> Set[int]:
    done: Set[int] = set()
    if not result_path.exists():
        return done
    try:
        with result_path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                obj = json.loads(line)
                idx = obj.get("chunk_index")
                if isinstance(idx, int):
                    done.add(idx)
    except Exception as e:
        logging.warning("读取已完成索引失败 不启用断点续跑 文件=%s 错误=%s", str(result_path), e)
    return done


# ----------------- 主处理逻辑 -----------------
def process_prompt_file(prompt_file: Path, sleep_s: float, per_call_timeout: Optional[float]) -> Tuple[int, int]:
    """
    处理单个 *_coref_prompt.json
    返回 (成功写入条数, 跳过条数)
    """
    wid = prompt_file.name.split("_")[0]
    entity_dir = prompt_file.parent
    result_path = entity_dir / f"{wid}_coref_result.jsonl"
    ensure_parent(result_path)

    try:
        prompts = json.loads(prompt_file.read_text(encoding="utf-8"))
        if not isinstance(prompts, list):
            raise ValueError("prompt 文件内容应为 list")
    except Exception as e:
        logging.error("读取 prompt 失败 文件=%s 错误=%s", str(prompt_file), e)
        append_entity_log(entity_dir, f"[ERROR] 读取 prompt 失败 文件={prompt_file.name} 错误={e}")
        return 0, 0

    done = load_done_indices(result_path)
    append_entity_log(entity_dir, f"[INFO] 开始处理 {prompt_file.name} 条数={len(prompts)} 已完成={len(done)}")

    success = 0
    skipped = 0

    for entry in prompts:
        prompt = entry.get("prompt", "")
        index = entry.get("chunk_index")

        if isinstance(index, int) and index in done:
            skipped += 1
            append_entity_log(entity_dir, f"[INFO] 跳过 index={index} 已存在")
            continue

        try:
            resolved = call_deepseek(user_prompt=prompt, system_prompt=SYSTEM_PROMPT, timeout=per_call_timeout)
        except Exception as e:
            logging.warning("模型调用失败 wid=%s index=%s 错误=%s", wid, index, e)
            append_entity_log(entity_dir, f"[WARN] 模型调用失败 index={index} 错误={e}")
            continue

        if not resolved or not str(resolved).strip():
            logging.warning("模型无返回 wid=%s index=%s 跳过", wid, index)
            append_entity_log(entity_dir, f"[WARN] 模型无返回 index={index}")
            continue

        rec = {"chunk_index": index, "resolved": str(resolved).strip()}
        try:
            with result_path.open("a", encoding="utf-8") as out_f:
                out_f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            success += 1
            append_entity_log(entity_dir, f"[INFO] 写入成功 index={index}")
        except Exception as e:
            logging.error("写入失败 wid=%s index=%s 错误=%s", wid, index, e)
            append_entity_log(entity_dir, f"[ERROR] 写入失败 index={index} 错误={e}")

        if sleep_s > 0:
            time.sleep(sleep_s)

    logging.info("完成 wid=%s 成功=%d 跳过=%d 输出=%s", wid, success, skipped, str(result_path))
    append_entity_log(entity_dir, f"[INFO] 完成 {prompt_file.name} 成功={success} 跳过={skipped}")
    return success, skipped


def main() -> None:
    ap = argparse.ArgumentParser(description="核心指代消解 批量执行器（DeepSeek）")
    ap.add_argument("--data-dir", type=Path, required=True, help="data 根目录")
    ap.add_argument("--sleep", type=float, default=0.0, help="两次模型调用间隔秒")
    ap.add_argument("--call-timeout", type=float, default=None, help="单次调用超时时间 秒 可选")
    args = ap.parse_args()

    data_dir = args.data_dir.resolve()
    if not data_dir.exists():
        print(f"无效 data 目录：{data_dir}")
        sys.exit(1)

    setup_global_logging(data_dir)

    prompt_files = sorted(data_dir.rglob("*_coref_prompt.json"))
    total = len(prompt_files)
    if total == 0:
        logging.warning("未找到任何 *_coref_prompt.json 文件 data-dir=%s", str(data_dir))
        return

    logging.info("读取到 %d 个实体 prompt 文件", total)

    grand_succ = 0
    grand_skip = 0
    for i, pf in enumerate(prompt_files, 1):
        logging.info("处理进度 %d/%d 文件=%s", i, total, pf.name)
        s, k = process_prompt_file(pf, sleep_s=args.sleep, per_call_timeout=args.call_timeout)
        grand_succ += s
        grand_skip += k

    logging.info("全部完成 总成功条数=%d 总跳过条数=%d", grand_succ, grand_skip)


if __name__ == "__main__":
    main()
