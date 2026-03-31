# usage: python 03_run_evaluator.py --category human --round 2 --entity_num 2000 --part 1
# run bash in linux: for i in {1..10}; do python 03_run_evaluator.py --category human --round 2 --entity_num 2000 --part $i; done
# run in windows powershell: 1..10 | ForEach-Object { python 03_run_evaluator.py --category human --round 2 --entity_num 2000 --part $_ }

import os
import json
import logging
import time
import argparse
from pathlib import Path
from typing import Dict, Any, Optional
from datetime import datetime
from openai import OpenAI, APIError

# --- 核心配置 ---
LLM_MODEL = "gpt-4.1-nano-2025-04-14"
MAX_RETRIES = 5
INITIAL_DELAY = 5
OUTPUT_EVAL_FILE = "evaluation_results.jsonl"

# --- 使用优化版 System Prompt (保持不变) ---
SYSTEM_INSTRUCTION = r"""
You are a knowledge alignment evaluator.
Your task is to determine how well a sentence entails a triple.

You must answer:
- Q1: Does the sentence support the triple (subject–predicate–object) as a factual statement? (Yes / No / Not Sure)
- Q2: What is the alignment level? (Choose exactly one: A / B / C / D)
- Q3: How confident are you in your answers? (Score 1–5, where 1 = lowest confidence, 5 = highest confidence)

Levels (for Q2):
A. Strict Match — The sentence states the triple explicitly with the same predicate wording. Subject and object are clearly mentioned.
B. Semantic Match — The triple is clearly supported but expressed with different wording, synonyms, or paraphrasing.
C. Ambiguous — The sentence and triple are related, but support is unclear or indirect, requiring assumptions.
D. No Match — The sentence does not support the triple; key elements are absent, unrelated, or contradicted.

Decision Procedure:
Step 0 — Scope & Normalization
- Only use the given sentence, triple, and the given predicate definition. Do not use any external knowledge.
- Allow clear in-sentence coreference (e.g., pronouns).
- Treat inflectional variants of words as equivalent.

Step 1 — Locate Subject & Object
- If the sentence is not a meaningful complete sentence or is truncated mid-clause → Q2 = D; Q1 = No.
- If both subject and object are not clearly identifiable in the sentence → Q2 = D; Q1 = No.

Step 2 — Check Predicate (Exact vs. Paraphrase)
- If the sentence expresses the predicate using the same wording (same verb/noun phrase, inflectional changes allowed) → Q2 = A; Q1 = Yes.
- Else, if the sentence clearly conveys the same relation using different wording, synonyms, paraphrase, or nominalization → Q2 = B; Q1 = Yes.

Step 3 — Ambiguity Checks
- Assign Q2 = C; Q1 = Not Sure if support is indirect, unclear, requires assumptions, or allows multiple interpretations.

Step 4 — No Match / Contradiction
- If the sentence contradicts the triple or does not express the relation at all → Q2 = D; Q1 = No.

Tie-Breakers
- Prefer B over A if both plausible.
- Between B and C, choose C unless the relation is explicitly asserted.

Output Format (exact):
Q1: <Yes/No/Not Sure>
Q2: <A/B/C/D>
Q3: <1–5>
Evidence: <exact span(s); if none, write "(no supporting span)">
Argument: <1–2 sentences>
"""

# --- Utility ---
def load_api_key(root_path: Path) -> Optional[str]:
    api_key = os.getenv("OPENAI_API_KEY")
    if api_key:
        return api_key

    config_path = root_path / "config.json"
    if not config_path.exists():
        return None

    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
        return config.get("OPENAI_API_KEY")
    except Exception:
        return None

def load_checkpoint(checkpoint_path: Path) -> Dict[str, Any]:
    if checkpoint_path.exists():
        try:
            with open(checkpoint_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            return {"entity_progress": {}}
    return {"entity_progress": {}}

def save_checkpoint(data: Dict[str, Any], checkpoint_path: Path):
    with open(checkpoint_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=4)

# --- 调用 LLM ---
def run_llm_evaluation(client: OpenAI, user_query: str) -> Optional[str]:
    for attempt in range(MAX_RETRIES):
        try:
            response = client.chat.completions.create(
                model=LLM_MODEL,
                messages=[
                    {"role": "system", "content": SYSTEM_INSTRUCTION},
                    {"role": "user", "content": user_query},
                ]
            )
            return response.choices[0].message.content.strip()

        except APIError as e:
            if e.code in ["rate_limit_exceeded", 429]:
                delay = INITIAL_DELAY * (2 ** attempt)
                logger.warning(f"Rate limit hit, retry in {delay}s")
                time.sleep(delay)
            else:
                logger.error(f"OpenAI API error: {e}")
                break
        except Exception as e:
            logger.error(f"Unexpected error: {e}", exc_info=True)
            break
    return None

# --- 处理逻辑 ---
def process_entity_prompts(client: OpenAI, entity_dir: Path, checkpoint_data: Dict[str, Any], checkpoint_path: Path):
    entity_id = entity_dir.name
    input_file = entity_dir / 'evaluate_prompt.jsonl'
    output_file = entity_dir / OUTPUT_EVAL_FILE

    if not input_file.exists():
        return

    try:
        with open(input_file, 'r', encoding='utf-8') as f:
            all_prompts = [json.loads(line) for line in f]
    except Exception as e:
        logger.error(f"Failed to read prompts for {entity_id}: {e}")
        return

    logger.info(f"Loaded {len(all_prompts)} prompts for entity {entity_id}.")

    processed_indices = checkpoint_data.get("entity_progress", {}).get(entity_id, [])
    processed_set = set(f"{p['triple_index']}-{p['sentence_index']}" for p in processed_indices)

    with open(output_file, 'a', encoding='utf-8') as outfile:
        first_five_results_printed = 0

        for prompt_data in all_prompts:
            key = f"{prompt_data['triple_index']}-{prompt_data['sentence_index']}"

            if key in processed_set:
                continue

            llm_result = run_llm_evaluation(client, prompt_data["user_query"])
            if llm_result is None:
                logger.error(f"Fatal LLM failure at {key}, stopping entity processing.")
                break

            if first_five_results_printed < 5:
                if first_five_results_printed == 0:
                    print(f"\n--- First 5 Successful LLM Results for Entity {entity_id} ---")
                print(f"Result [{first_five_results_printed + 1}/5] (Triple: {prompt_data['triple_index']}, Sentence: {prompt_data['sentence_index']})")
                print(llm_result)
                print("-" * 60)
                first_five_results_printed += 1

            record = {
                "triple_index": prompt_data["triple_index"],
                "sentence_index": prompt_data["sentence_index"],
                "llm_result": llm_result
            }
            outfile.write(json.dumps(record, ensure_ascii=False) + "\n")

            processed_indices.append({
                "triple_index": prompt_data["triple_index"],
                "sentence_index": prompt_data["sentence_index"]
            })
            checkpoint_data["entity_progress"][entity_id] = processed_indices
            save_checkpoint(checkpoint_data, checkpoint_path)

    logger.info(f"Finished entity {entity_id}. Processed count: {len(processed_indices)}.")

def main():
    parser = argparse.ArgumentParser(description="Run LLM evaluation for generated prompts.")
    parser.add_argument("--category", type=str, required=True)
    parser.add_argument("--round", type=int, required=True)
    parser.add_argument("--entity_num", type=int, required=True)
    parser.add_argument("--part", type=int, default=1)
    args = parser.parse_args()

    # 1. 路径构建
    ROOT_PATH = Path(__file__).parent
    SUB_DIR = f"{args.category}_round_{args.round}"
    PART_DIR = f"{args.category}_round_{args.round}_{args.entity_num}_part_{args.part}"
    BASE_WORKING_PATH = ROOT_PATH / SUB_DIR / PART_DIR

    LOG_DIR = BASE_WORKING_PATH / "logs"
    STATS_DIR = BASE_WORKING_PATH / "statistics"
    ALIGN_DIR = BASE_WORKING_PATH / "align"
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    STATS_DIR.mkdir(parents=True, exist_ok=True)

    # 2. 日志设置
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    LOG_FILE = LOG_DIR / f'run_evaluation_global_{timestamp}.log'
    ERROR_LOG_FILE = LOG_DIR / f'run_evaluator_error_{timestamp}.log'
    
    global logger
    logger = logging.getLogger(__name__)
    logger.setLevel(logging.INFO)
    
    fh_main = logging.FileHandler(LOG_FILE, mode='a', encoding='utf-8')
    fh_error = logging.FileHandler(ERROR_LOG_FILE, mode='a', encoding='utf-8')
    fh_error.setLevel(logging.ERROR)
    sh = logging.StreamHandler()
    
    formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
    for h in [fh_main, fh_error, sh]:
        h.setFormatter(formatter)
        logger.addHandler(h)

    # 3. 准备资源
    api_key = load_api_key(ROOT_PATH)
    if not api_key:
        logger.error("No API key found in config.json or environment.")
        return

    client = OpenAI(api_key=api_key)
    checkpoint_path = STATS_DIR / "evaluation_checkpoint.json"
    checkpoint = load_checkpoint(checkpoint_path)

    # 4. 运行
    if not ALIGN_DIR.exists():
        logger.error(f"Align directory not found: {ALIGN_DIR}")
        return

    for entity_dir in ALIGN_DIR.iterdir():
        if entity_dir.is_dir():
            process_entity_prompts(client, entity_dir, checkpoint, checkpoint_path)

if __name__ == "__main__":
    main()