import os
import json
import logging
import time
from pathlib import Path
from typing import Dict, Any, Optional
from openai import OpenAI, APIError

# --- 配置常量 ---
PROJECT_ROOT = Path(__file__).parent.parent
CONFIG_FILENAME = "config.json"
DATA_DIR = PROJECT_ROOT / "data-2"
CHECKPOINT_FILE = DATA_DIR / "evaluation_checkpoint.json"
MERGED_DATA_PATH = DATA_DIR / "merged-data"
OUTPUT_EVAL_FILE = "evaluation_results.jsonl"

LLM_MODEL = "gpt-4.1-nano-2025-04-14"
PRINT_INTERVAL = 50
MAX_RETRIES = 5
INITIAL_DELAY = 5

# --- 设置全局 Logging ---

from datetime import datetime

timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

LOG_FILE = DATA_DIR / 'logs' / f'run_evaluation_global_{timestamp}.log'
ERROR_LOG_FILE = DATA_DIR / 'logs' / f'run_evaluator_error_{timestamp}.log'

LOG_FILE.parent.mkdir(exist_ok=True)

# 主日志（INFO+WARNING+ERROR）
main_handler = logging.FileHandler(LOG_FILE, mode='a', encoding='utf-8')
main_handler.setLevel(logging.INFO)

# 错误日志（只记录 ERROR）
error_handler = logging.FileHandler(ERROR_LOG_FILE, mode='a', encoding='utf-8')
error_handler.setLevel(logging.ERROR)

# 控制台输出
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.INFO)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[main_handler, error_handler, console_handler]
)

logger = logging.getLogger(__name__)



# --- 使用优化版 System Prompt ---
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
def load_api_key() -> Optional[str]:
    api_key = os.getenv("OPENAI_API_KEY")
    if api_key:
        return api_key

    config_path = PROJECT_ROOT / CONFIG_FILENAME
    if not config_path.exists():
        return None

    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
        return config.get("OPENAI_API_KEY")
    except Exception:
        return None

def load_checkpoint() -> Dict[str, Any]:
    checkpoint_path = PROJECT_ROOT / CHECKPOINT_FILE
    if checkpoint_path.exists():
        try:
            with open(checkpoint_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            return {"entity_progress": {}}
    return {"entity_progress": {}}

def save_checkpoint(data: Dict[str, Any]):
    checkpoint_path = PROJECT_ROOT / CHECKPOINT_FILE
    with open(checkpoint_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=4)

# --- 调用 LLM（不解析结构化输出） ---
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

# --- 主流程 ---
def process_entity_prompts(client: OpenAI, entity_dir: Path, checkpoint_data: Dict[str, Any]):
    """
    处理单个实体文件夹下的所有提示文件，并调用 LLM。
    每个 entity 打印前 5 条成功处理的 LLM 结果（原始文本）。
    """
    entity_id = entity_dir.name
    input_file = entity_dir / 'evaluate_prompt.jsonl'
    output_file = entity_dir / OUTPUT_EVAL_FILE

    if not input_file.exists():
        logger.warning(f"No input file for {entity_id}")
        return

    # 加载所有待处理的 prompts
    try:
        with open(input_file, 'r', encoding='utf-8') as f:
            all_prompts = [json.loads(line) for line in f]
    except Exception as e:
        logger.error(f"Failed to read prompts for {entity_id}: {e}")
        return

    logger.info(f"Loaded {len(all_prompts)} prompts for entity {entity_id}.")

    # 初始化或加载已处理的 progress
    processed_indices = checkpoint_data.get("entity_progress", {}).get(entity_id, [])
    processed_set = set(f"{p['triple_index']}-{p['sentence_index']}" for p in processed_indices)

    # 打开输出文件
    with open(output_file, 'a', encoding='utf-8') as outfile:

        # 每个 entity 只打印前 5 条
        first_five_results_printed = 0

        # 遍历所有提示数据
        for prompt_data in all_prompts:
            key = f"{prompt_data['triple_index']}-{prompt_data['sentence_index']}"

            # 跳过已处理
            if key in processed_set:
                continue

            # 调用 LLM
            llm_result = run_llm_evaluation(client, prompt_data["user_query"])
            if llm_result is None:
                logger.error(f"Fatal LLM failure at {key}, stopping entity processing.")
                break

            # --- Print first 5 results (raw model output) ---
            if first_five_results_printed < 5:
                if first_five_results_printed == 0:
                    print(f"\n--- First 5 Successful LLM Results for Entity {entity_id} ---")

                print(
                    f"Result [{first_five_results_printed + 1}/5] "
                    f"(Triple: {prompt_data['triple_index']}, Sentence: {prompt_data['sentence_index']})"
                )
                print(llm_result)
                print("-" * 60)

                first_five_results_printed += 1
            # --------------------------------------------------

            # 写入结果到文件（逐行 JSON）
            record = {
                "triple_index": prompt_data["triple_index"],
                "sentence_index": prompt_data["sentence_index"],
                "llm_result": llm_result
            }
            outfile.write(json.dumps(record, ensure_ascii=False) + "\n")

            # 更新 checkpoint
            processed_indices.append({
                "triple_index": prompt_data["triple_index"],
                "sentence_index": prompt_data["sentence_index"]
            })
            checkpoint_data["entity_progress"][entity_id] = processed_indices
            save_checkpoint(checkpoint_data)

    logger.info(f"Finished processing entity {entity_id}. Total processed: {len(processed_indices)}.")


def main():
    api_key = load_api_key()
    if not api_key:
        logger.error("No API key found.")
        return

    client = OpenAI(api_key=api_key)
    checkpoint = load_checkpoint()

    for entity_dir in MERGED_DATA_PATH.iterdir():
        if entity_dir.is_dir():
            process_entity_prompts(client, entity_dir, checkpoint)

if __name__ == "__main__":
    main()
