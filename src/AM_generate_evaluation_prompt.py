import os
import json
import logging
import csv
import re
from pathlib import Path
from typing import Dict, List, Any

# 设置全局 logging
LOG_FILE_PATH = Path(__file__).parent.parent / "data-2" / "logs" / "generate_prompts_global.log"
LOG_FILE_PATH.parent.mkdir(exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(LOG_FILE_PATH, mode='w', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# CSV 统计文件路径 (与 match_data.py 使用的路径相同)
STATS_CSV_PATH = Path(__file__).parent.parent / "data-2" / "statistics" / "match_stats.csv"


def get_user_query_template() -> str:
    """
    返回用于格式化 LLM 用户查询的模板字符串。
    """
    user_query_template = """
    Strictly follow the system instruction to perform the entailment judgment for the following sentence and triple:

    【Sentence】
    {sentence_text}

    【Triple】
    Subject Label: {subject_label}
    Predicate Label: {predicate_label}
    Object Label: {object_label}

    【Predicate Definition】
    {predicate_definition}
    """
    return user_query_template


def update_match_stats_csv(qid: str, prompts_count: int):
    """
    读取现有的 match_stats.csv，为指定 QID 更新 'prompts generated' 字段，并重写文件。
    """
    data: List[Dict[str, Any]] = []
    
    # 定义 CSV 文件的列名，确保新列存在
    fieldnames = [
        "wikidata_id",
        "name",
        "total triples",
        "triples with at least one match",
        "triples with zero matches",
        "triples with more than ten matches",
        "prompts generated" # <--- 新增列
    ]

    try:
        # 1. 读取现有数据
        if STATS_CSV_PATH.exists():
            with open(STATS_CSV_PATH, 'r', newline='', encoding='utf-8') as csvfile:
                reader = csv.DictReader(csvfile)
                for row in reader:
                    # 确保所有行都有 'prompts generated' 键，即使值为空
                    if 'prompts generated' not in row:
                        row['prompts generated'] = ''
                    data.append(row)
        
        # 2. 更新或添加数据
        updated = False
        for row in data:
            if row['wikidata_id'] == qid:
                row['prompts generated'] = prompts_count
                updated = True
                break
        
        if not updated:
             # 如果 QID 不存在（不应该发生，但作为安全措施），则添加新行
             logger.warning(f"QID {qid} not found in existing CSV. Skipping CSV update.")
             return

        # 3. 写入更新后的数据
        with open(STATS_CSV_PATH, 'w', newline='', encoding='utf-8') as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(data)
        
    except Exception as e:
        logger.error(f"Failed to update statistics CSV file for QID {qid}: {e}")


def get_wikidata_id(folder_name: str) -> str | None:
    """从文件夹名称中提取 Wikidata ID (Qxxx)。"""
    match = re.match(r'^(Q\d+)_', folder_name)
    if match:
        return match.group(1)
    return None

def generate_prompts(root_dir: Path):
    """
    遍历实体文件夹，生成蕴含判断提示并保存为 JSONL。
    """
    logger.info(f"Starting prompt generation in: {root_dir}")

    # 获取用户查询模板
    user_query_template = get_user_query_template()
    
    total_prompts_generated = 0

    for entity_dir in root_dir.iterdir():
        if not entity_dir.is_dir():
            continue

        entity_id_full = entity_dir.name
        qid = get_wikidata_id(entity_id_full)

        if not qid:
            logger.warning(f"Skipping folder {entity_id_full}: Cannot parse Wikidata ID (QID).")
            continue

        # 输入文件路径
        input_path = entity_dir / 'triple_sentence_match.json'
        # 输出文件路径
        output_path = entity_dir / 'evaluate_prompt.jsonl'
        
        if not input_path.exists():
            logger.warning(f"Missing input file for {entity_id_full}: {input_path.name}, skipping prompt generation.")
            continue

        logger.info(f"\nProcessing entity: {entity_id_full} (QID: {qid})")
        
        try:
            with open(input_path, "r", encoding="utf-8") as f:
                matched_triples = json.load(f)
            
            entity_prompts_count = 0
            prompts_to_save = []

            for triple_match_group in matched_triples:
                subject_label = triple_match_group.get("subject_label", "")
                predicate_label = triple_match_group.get("predicate_label", "")
                object_label = triple_match_group.get("object_label", "")
                
                # 假设 triple_sentence_match.json 包含 predicate_description
                predicate_definition = triple_match_group.get("predicate_description", "No definition provided.") 

                if not predicate_definition:
                     logger.warning(f"Triple {triple_match_group['triple_index']} missing 'predicate_description'. Using placeholder.")
                     predicate_definition = "No definition provided."
                
                for sentence_match in triple_match_group.get("matched_sentences", []):
                    sentence_text = sentence_match.get("sentence", "")
                    sentence_index = sentence_match.get("sentence_index", "N/A")
                    
                    # 使用模板生成用户查询提示
                    user_query = user_query_template.format(
                        sentence_text=sentence_text,
                        subject_label=subject_label,
                        predicate_label=predicate_label,
                        object_label=object_label,
                        predicate_definition=predicate_definition
                    )
                    
                    # 组装 JSONL 行数据 (只包含 user_query)
                    prompt_data = {
                        "triple_index": triple_match_group.get("triple_index"),
                        "sentence_index": sentence_index,
                        "user_query": user_query # <--- 只保存 user_query
                    }
                    
                    prompts_to_save.append(prompt_data)
                    entity_prompts_count += 1
            
            # 4. 保存 JSONL 文件
            with open(output_path, 'w', encoding='utf-8') as f:
                for prompt in prompts_to_save:
                    f.write(json.dumps(prompt, ensure_ascii=False) + '\n')
            
            total_prompts_generated += entity_prompts_count
            logger.info(f"Generated {entity_prompts_count} prompts and saved to {output_path.name}")
            
            # 5. 更新 CSV 统计文件
            update_match_stats_csv(qid, entity_prompts_count)

        except Exception as e:
            logger.error(f"Failed to generate prompts for {entity_id_full}: {e}", exc_info=True)

    logger.info(f"\n✅ Prompt generation finished. Total prompts generated across all entities: {total_prompts_generated}")


if __name__ == '__main__':
    PROJECT_ROOT = Path(__file__).parent.parent
    MERGED_DATA_PATH = PROJECT_ROOT / "data-2" / "merged-data"
    
    if not MERGED_DATA_PATH.is_dir():
        logger.error(f"Error: Cannot find 'merged-data' directory at {MERGED_DATA_PATH}. Ensure the prior merge script was run.")
    else:
        generate_prompts(MERGED_DATA_PATH)