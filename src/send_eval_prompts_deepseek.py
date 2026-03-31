#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
发送对齐评测提示到 DeepSeek

示例：
python send_eval_prompts_deepseek.py --data-root ./data_subset --print-every 5

说明：
- 读取: {data-root}/evaluation_prompt/*.jsonl 里每条的 user_prompt
- 系统提示：默认使用内置 SYSTEM_PROMPT_COMBINED，可用 --system-prompt 指定 txt 文件覆盖
- 输出：{data-root}/match_eval_model_results/{QID}.jsonl
- 全局日志：{data-root}/../logs/send_eval_prompts.log
- 断点续跑：{data-root}/match_eval_model_results/_resume_state.json 与已写行数共同决定起始索引
- 每 N 条打印一次原始响应，默认 5，含第 1 条
"""

from __future__ import annotations
import os
import sys
import json
import time
import argparse
import logging
from pathlib import Path
from typing import Dict, Any, Iterable, List, Optional

# ======================= DeepSeek 调用封装 =========================
from openai import OpenAI
from openai import APIError, APITimeoutError, RateLimitError
from Call_DeepSeek_reasoning import call_deepseek_reasoner as call_deepseek


# ======================= 系统提示（可外部覆写） =====================

SYSTEM_PROMPT = r"""
You are a knowledge alignment evaluator.
Your task is to determine how well a triple matches a single sentence.

You must answer:
- Q1: Does the triple (subject, predicate, object) clearly match the given sentence? (Yes / No / Not Sure)
- Q2: What is the alignment level? (Choose exactly one: A / B / C / D)
- Q3: How confident are you in your answers? (Score 1–5, where 1 = lowest confidence, 5 = highest confidence)

Levels (for Q2):
A. Strict Match — The sentence states the triple explicitly with the same predicate wording. Subject and object are clearly mentioned.
B. Semantic Match — The triple is clearly supported but expressed with different wording, synonyms, or paraphrasing.
C. Ambiguous — The sentence and triple are related, but support is unclear or indirect, requiring assumptions.
D. No Match — The sentence does not support the triple; key elements are absent, unrelated, or contradicted.

Decision Procedure:
Step 0 — Scope & Normalization
- Only use the given sentence, triple, and the given predicate definition. Do not use any external knowledge. Allow clear in-sentence coreference. Treat inflectional variants as the same word.

Step 1 — Locate Subject & Object
- If the sentence is not a complete sentence → Q2 = D; Q1 = No.
- If both subject and object are not clearly identifiable in the sentence → Q2 = D; Q1 = No.

Step 2 — Check Predicate (Exact vs. Paraphrase)
- If the sentence uses the same predicate wording (same lemma/fixed expression) connecting subject and object → Q2 = A; Q1 = Yes.
- Else, if the sentence clearly asserts the same relation with different wording (synonyms/paraphrase/nominalization) → Q2 = B; Q1 = Yes.

Step 3 — Ambiguity Checks
- Assign Q2 = C; Q1 = Not Sure if support is unclear or indirect, relies on assumptions, or multiple readings exist.

Step 4 — No Match or Contradiction
- If the sentence contradicts or does not express the relation → Q2 = D; Q1 = No.

Tie-Breakers
- Prefer A over B if both plausible. Between B and C, choose C unless the relation is explicitly asserted.

Output Format (exact):
Q1: <Yes/No/Not Sure>
Q2: <A/B/C/D>
Q3: <1–5>
Evidence: <exact span(s); if none, write "(no supporting span)">
Argument: <1–2 sentences>
""".strip()

EXAMPLE_BLOCK = """### Here is an example set
# Example 1 A
## Sentence: "Maria Skłodowski's father, Władysław Skłodowski, was an atheist."
## Triple: Marie Curie - father - Władysław Skłodowski
## Predicate Definition: male parent of the subject. For stepfather, use "stepparent" (P3448)
Q1: Yes
Q2: A
Q3: 5
Evidence: "Maria Skłodowski's father, Władysław Skłodowski"
Argument: The sentence directly expresses the relation using the same predicate wording and names both entities.

# Example 2 B
## Sentence: "Maria Skłodowska tutored, studied at the Flying University, and began her practical scientific training in a chemistry laboratory in Warsaw."
## Triple: Marie Curie - educated at - Flying University
## Predicate Definition: educational institution attended by subject
Q1: Yes
Q2: B
Q3: 4
Evidence: "studied at the Flying University"
Argument: Clear paraphrase of educated at and the entities are explicit.

# Example 3 C
## Sentence: "Marie Curie was the first woman to become a professor at the University of Paris."
## Triple: Marie Curie - educated at - University of Paris
## Predicate Definition: educational institution attended by subject
Q1: Not Sure
Q2: C
Q3: 3
Evidence: "professor at the University of Paris"
Argument: Mentions entities but asserts professorship rather than education.

# Example 4 D
## Sentence: "Kazimierz Żorawski soon earned a doctorate and pursued an academic career as a mathematician."
## Triple: Marie Curie - academic degree - doctorate
## Predicate Definition: academic degree obtained by subject
Q1: No
Q2: D
Q3: 5
Evidence: (no supporting span)
Argument: The sentence is about Kazimierz Żorawski, not the subject.
---""".strip()

SYSTEM_PROMPT_COMBINED = f"{SYSTEM_PROMPT}\n\n{EXAMPLE_BLOCK}"

# ======================= 日志与基本工具 ============================

def setup_logging(global_log_path: Path) -> None:
    global_log_path.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger()
    logger.setLevel(logging.INFO)
    logger.handlers.clear()

    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", "%Y-%m-%d %H:%M:%S")
    fh = logging.FileHandler(global_log_path, mode="a", encoding="utf-8")
    fh.setFormatter(fmt)
    ch = logging.StreamHandler(sys.stdout)
    ch.setFormatter(fmt)

    logger.addHandler(fh)
    logger.addHandler(ch)

def read_jsonl(path: Path) -> Iterable[Dict[str, Any]]:
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            yield json.loads(line)

def count_lines(path: Path) -> int:
    if not path.exists():
        return 0
    n = 0
    with open(path, "r", encoding="utf-8") as f:
        for _ in f:
            n += 1
    return n

def discover_prompt_files(prompts_dir: Path) -> List[Path]:
    """
    递归发现所有 .jsonl 提示文件。
    注意：只用一次 **/*.jsonl，避免与 *.jsonl 重复计数。
    """
    if not prompts_dir.exists():
        return []
    found = list(prompts_dir.glob("**/*.jsonl"))
    # 去重（同一路径对象可能出现多次）
    uniq = []
    seen = set()
    for fp in found:
        rp = fp.resolve()
        if rp in seen:
            continue
        seen.add(rp)
        uniq.append(fp)
    return sorted(uniq)


def qid_from_file(p: Path) -> str:
    # 假设文件名形如 Q76_*.jsonl 或直接 Q76.jsonl
    stem = p.stem
    if stem.startswith("Q"):
        return stem.split("_")[0]
    # 否则用上级文件夹名兜底
    parent = p.parent.name
    return parent if parent.startswith("Q") and parent[1:].isdigit() else stem

def load_system_prompt_from_file(path: Optional[Path]) -> str:
    if not path:
        return SYSTEM_PROMPT_COMBINED
    return Path(path).read_text(encoding="utf-8").strip()

# ======================= 主流程 ============================

def process_one_file(
    prompts_path: Path,
    results_dir: Path,
    system_prompt_text: str,
    print_every: int,
    model_name: str,
    temperature: float,
    timeout: float,
) -> None:
    qid = qid_from_file(prompts_path)
    out_path = results_dir / f"{qid}_evaluation_results.jsonl"
    state_path = results_dir / "_resume_state.json"
    state: Dict[str, int] = {}
    if state_path.exists():
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
        except Exception:
            state = {}

    # 以“已写行数”和“状态记录”较大者作为起点
    written = count_lines(out_path)
    start_idx = max(int(state.get(qid, 0)), written)

    prompts = list(read_jsonl(prompts_path))
    total = len(prompts)
    logging.info("开始处理 qid=%s 文件=%s total=%d 从 index=%d 续跑", qid, str(prompts_path), total, start_idx)

    # 逐条发送
    with open(out_path, "a", encoding="utf-8") as outf:
        for i in range(start_idx, total):
            item = prompts[i]
            # 新结构：仅有 user_prompt
            user_prompt = item.get("user_prompt", "")
            if not user_prompt:
                logging.warning("qid=%s 第 %d 条缺少 user_prompt 跳过", qid, i)
                continue

            try:
                resp = call_deepseek(
                    user_prompt=user_prompt,
                    system_prompt=system_prompt_text,
                    model_name=model_name,
                    temperature=temperature,
                    timeout=timeout,
                )
            except Exception as e:
                resp = f"ERROR: {e}"

            # 透传关键信息 方便对齐评测回写
            out_obj = {
                "triple_index": item.get("triple_index"),
                "subject_id": item.get("subject_id"),
                "predicate_id": item.get("predicate_id"),
                "object_id": item.get("object_id"),
                "subject_label": item.get("subject_label"),
                "predicate_label": item.get("predicate_label"),
                "object_label": item.get("object_label"),
                "predicate_description": item.get("predicate_description"),
                "eval_sentence": item.get("eval_sentence"),
                "response": resp,
            }
            outf.write(json.dumps(out_obj, ensure_ascii=False) + "\n")
            outf.flush()

            # 进度与抽样打印
            done = i + 1
            logging.info("qid=%s 进度 %d/%d", qid, done, total)
            # 从第一条开始每 N 条打印一次原始响应
            if ((done - start_idx) - 1) % print_every == 0:
                logging.info("qid=%s 第 %d 条原始响应：\n%s", qid, done, resp)

            # 更新断点
            state[qid] = done
            tmp = state_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, state_path)

    logging.info("完成 qid=%s 输出=%s", qid, str(out_path))

def main() -> None:
    ap = argparse.ArgumentParser(description="发送 evaluation prompts 到 DeepSeek 模型")
    ap.add_argument("--data-root", type=Path, required=True, help="数据根目录，如 ./data_subset")
    ap.add_argument("--prompts-dir-name", type=str, default="evaluation_prompt", help="prompt 子目录名 默认 evaluation_prompt")
    ap.add_argument("--results-dir-name", type=str, default="match_eval_model_results", help="结果子目录名")
    ap.add_argument("--system-prompt", type=Path, default=None, help="外部系统提示 txt 路径 可选")
    ap.add_argument("--model", type=str, default=os.getenv("DEEPSEEK_MODEL", "deepseek-chat"), help="模型名")
    ap.add_argument("--temp", type=float, default=float(os.getenv("DEEPSEEK_TEMP", "0.0")), help="temperature")
    ap.add_argument("--timeout", type=float, default=float(os.getenv("DEEPSEEK_TIMEOUT", "60")), help="单条请求超时秒")
    ap.add_argument("--print-every", type=int, default=5, help="每 N 条打印一次原始响应 默认 5 从第一条开始")
    args = ap.parse_args()

    data_root = args.data_root.resolve()
    prompts_dir = data_root / args.prompts_dir_name
    results_dir = data_root / args.results_dir_name
    results_dir.mkdir(parents=True, exist_ok=True)

    # 全局日志：与 data 同级 logs 目录
    global_logs_dir = data_root.parent / "logs"
    global_log_file = global_logs_dir / "send_eval_prompts.log"
    setup_logging(global_log_file)
    logging.info("数据根目录=%s", str(data_root))
    logging.info("Prompts 目录=%s", str(prompts_dir))
    logging.info("结果目录=%s", str(results_dir))
    logging.info("全局日志=%s", str(global_log_file))

    # 系统提示
    system_prompt_text = load_system_prompt_from_file(args.system_prompt)
    logging.info("系统提示长度=%d", len(system_prompt_text))

    files = discover_prompt_files(prompts_dir)
    if not files:
        logging.warning("未在 %s 下发现任何 *.jsonl", str(prompts_dir))
        return

    logging.info("共发现 %d 个 prompt 文件 开始处理", len(files))
    for idx, p in enumerate(files, 1):
        logging.info("总进度 %d/%d 文件=%s", idx, len(files), str(p))
        try:
            process_one_file(
                prompts_path=p,
                results_dir=results_dir,
                system_prompt_text=system_prompt_text,
                print_every=args.print_every,
                model_name=args.model,
                temperature=args.temp,
                timeout=args.timeout,
            )
        except Exception as e:
            logging.exception("处理失败 文件=%s 错误=%s", str(p), e)

    logging.info("全部完成 共处理 %d 个文件", len(files))

if __name__ == "__main__":
    main()
