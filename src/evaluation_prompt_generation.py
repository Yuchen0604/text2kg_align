#!/usr/bin/env python3
"""
Usage

Windows PowerShell
python .\evaluation_prompt_generation.py --data .\data_subset

Linux/macOS
python ./evaluation_prompt_generation.py --data ./data_subset
"""

from __future__ import annotations
import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Dict, List, Any, Iterable, Tuple

# ===================== 配置：系统提示与示例 =====================

SYSTEM_PROMPT = r"""
You are a knowledge alignment evaluator.
Your task is to determine how well a sentence entails a triple.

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
- Assign Q2 = C; Q1 = Not Sure if support is unclear/indirect, relies on assumptions, or multiple readings exist.

Step 4 — No Match / Contradiction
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
## Sentence: "Maria Skłodowska tutored, studied at the Flying University..."
## Triple: Marie Curie - educated at - Flying University
## Predicate Definition: educational institution attended by subject
Q1: Yes
Q2: B
Q3: 4
Evidence: "studied at the Flying University"
Argument: Clear paraphrase of "educated at" and entities are explicit.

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
## Sentence: "Kazimierz Żorawski soon earned a doctorate..."
## Triple: Marie Curie - academic degree - doctorate
## Predicate Definition: academic degree obtained by subject
Q1: No
Q2: D
Q3: 5
Evidence: (no supporting span)
Argument: The sentence is about Kazimierz Żorawski, not the subject.
---""".strip()


# ===================== 日志 =====================

def setup_root_logging(log_path: Path) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger()
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", "%Y-%m-%d %H:%M:%S")

    fh = logging.FileHandler(log_path, mode="a", encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    ch = logging.StreamHandler(sys.stdout)
    ch.setFormatter(fmt)
    logger.addHandler(ch)

    logging.info("全局日志写入 %s", str(log_path))


# ===================== 工具 =====================

def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))

def write_jsonl(path: Path, rows: List[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

def iter_entity_dirs(data_root: Path) -> Iterable[Path]:
    for p in data_root.iterdir():
        if p.is_dir() and p.name.startswith("Q"):
            # 形如 Q95_Google
            yield p

def parse_qid_subject_from_dirname(name: str) -> Tuple[str, str]:
    if "_" in name:
        qid, rest = name.split("_", 1)
        return qid, rest
    return name, ""


# ===================== Prompt 构造 =====================

def build_user_prompt(sentence: str, subject: str, predicate: str, predicate_definition: str, obj: str) -> str:
    # 只生成用户提示 不包含系统说明与示例
    return (
        "Now evaluate the following pair using the decision procedure and output format:\n"
        + f'### Sentence: "{sentence}"\n'
        + "### Triple:\n"
        + f"Subject: {subject}\n"
        + f"Predicate: {predicate}\n"
        + f"Predicate Definition: {predicate_definition}\n"
        + f"Object: {obj}\n\n"
        + "Provide your answers strictly in this format:\n"
        + "Q1:\nQ2:\nQ3:\nEvidence:\nArgument:\n"
    )



# ===================== 主流程 =====================

def process_entity_file(entity_dir: Path, qid: str) -> Tuple[int, List[Dict[str, Any]]]:
    """
    读取 {qid}_triple_sentence_match.json
    - 仅保留 matched_sentences 非空的三元组
    - 为每个匹配句生成一条 prompt
    返回: (本实体生成条数, rows)
    """
    in_file = entity_dir / f"{qid}_triple_sentence_match.json"
    if not in_file.exists():
        logging.warning("实体 %s 缺少输入文件 %s", qid, str(in_file))
        return 0, []

    try:
        triples = read_json(in_file)
    except Exception:
        logging.exception("解析失败：%s", str(in_file))
        return 0, []

    if not isinstance(triples, list):
        logging.warning("输入结构不是 list 跳过 实体=%s 文件=%s", qid, str(in_file))
        return 0, []

    rows: List[Dict[str, Any]] = []
    generated = 0

    for item in triples:
        matches = item.get("matched_sentences") or []
        if not isinstance(matches, list) or not matches:
            # 规则：matched_sentences 为空则丢弃
            continue

        triple_index = item.get("triple_index")
        subject = item.get("subject_label", "")
        predicate = item.get("predicate_label", "")
        obj = item.get("object_label", "")
        pred_def = item.get("predicate_description", "")

        for m in matches:
            sent = (m.get("sentence") or "").strip()
            if not sent:
                continue
            prompt_text = build_user_prompt(sent, subject, predicate, pred_def, obj)

            row = {
                "triple_index": triple_index,
                "subject_id": item.get("subject_id"),
                "predicate_id": item.get("predicate_id"),
                "object_id": item.get("object_id"),
                "subject_label": subject,
                "predicate_label": predicate,
                "object_label": obj,
                "predicate_description": pred_def,
                "eval_sentence": sent,
                "user_prompt": prompt_text,   # 只保存用户提示
            }

            rows.append(row)
            generated += 1

    # 打印若干条示例 prompt 预览
    if rows:
        logging.info("实体 %s 生成 prompts=%d", qid, generated)
        for i, r in enumerate(rows[:3]):
            prev = r["user_prompt"].replace("\n", " ")[:220]
            logging.info("样例 prompt[%d] qid=%s triple_index=%s preview=%s...", i, qid, r.get("triple_index"), prev)
    else:
        logging.info("实体 %s 未生成任何 prompt", qid)

    return generated, rows


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate evaluation prompts from triple-sentence matches into a single folder")
    ap.add_argument("--data", type=Path, required=True, help="数据根目录 如 ./data_subset")
    args = ap.parse_args()

    data_root = args.data.resolve()
    if not data_root.exists():
        print(f"数据目录不存在: {data_root}")
        sys.exit(1)

    # 全局日志路径：与 data 同级
    logs_dir = data_root.parent / "logs"
    setup_root_logging(logs_dir / "eval_prompt_generation.log")

    # 统一输出目录：在 data 下创建 evaluation_prompt
    out_root = data_root / "evaluation_prompt"
    out_root.mkdir(parents=True, exist_ok=True)
    logging.info("统一输出目录 %s", str(out_root))

    total_entities = 0
    total_prompts = 0

    for ent_dir in iter_entity_dirs(data_root):
        qid, subject = parse_qid_subject_from_dirname(ent_dir.name)
        if not qid or not qid.startswith("Q"):
            continue

        total_entities += 1
        n, rows = process_entity_file(ent_dir, qid)
        total_prompts += n

        if rows:
            out_path = out_root / f"{qid}_evaluation_prompts.jsonl"
            write_jsonl(out_path, rows)
            logging.info("实体 %s 写入 %d 条 -> %s", qid, n, str(out_path))

    logging.info("完成 实体数=%d 总生成 prompts=%d", total_entities, total_prompts)
    print(f"Done. Entities={total_entities}, Total prompts={total_prompts}")


if __name__ == "__main__":
    main()
