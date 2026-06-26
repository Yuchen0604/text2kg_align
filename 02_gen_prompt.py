# usage: python 02_gen_prompt.py --category album --round 1 --entity_num 200 --part 9
# run bash in linux: for i in {2..10}; do python 02_gen_prompt.py --category album --round 1 --entity_num 200 --part $i; done
# run in windows powershell: 2..10 | ForEach-Object { python 02_gen_prompt.py --category album --round 1 --entity_num 200 --part $_ }

import os
import json
import logging
import csv
import re
import argparse
from pathlib import Path
from typing import Dict, List, Any

def get_wikidata_id(folder_name: str) -> str | None:
    """从文件夹名称中提取 Wikidata ID (Qxxx)。"""
    match = re.match(r'^(Q\d+)_', folder_name)
    if match:
        return match.group(1)
    return None

def get_user_query_template() -> str:
    """返回用于格式化 LLM 用户查询的模板字符串。"""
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

def update_match_stats_csv(qid: str, prompts_count: int, csv_path: Path):
    """
    读取现有的 match_stats.csv，为指定 QID 更新 'prompts generated' 字段。
    """
    data: List[Dict[str, Any]] = []
    fieldnames = [
        "wikidata_id", "name", "total triples", 
        "triples with at least one match", "triples with zero matches", 
        "triples with more than ten matches", "prompts generated"
    ]

    try:
        if csv_path.exists():
            with open(csv_path, 'r', newline='', encoding='utf-8') as csvfile:
                reader = csv.DictReader(csvfile)
                for row in reader:
                    if 'prompts generated' not in row:
                        row['prompts generated'] = ''
                    data.append(row)
        
        updated = False
        for row in data:
            if row['wikidata_id'] == qid:
                row['prompts generated'] = prompts_count
                updated = True
                break
        
        if not updated:
             logger.warning(f"QID {qid} not found in existing CSV. Skipping CSV update.")
             return

        with open(csv_path, 'w', newline='', encoding='utf-8') as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(data)
    except Exception as e:
        logger.error(f"Failed to update statistics CSV file for QID {qid}: {e}")

def generate_prompts(base_path: Path, csv_path: Path, output_root: Path):
    """
    遍历 align 文件夹，基于匹配结果生成 Prompt。
    """
    align_root = base_path / "align"
    if not align_root.exists():
        logger.error(f"找不到匹配结果目录: {align_root}")
        return

    logger.info(f"Starting prompt generation in: {align_root}")
    user_query_template = get_user_query_template()
    total_prompts_generated = 0

    # 遍历 align 目录下的实体文件夹
    for entity_dir in align_root.iterdir():
        if not entity_dir.is_dir():
            continue

        entity_folder_name = entity_dir.name
        qid = get_wikidata_id(entity_folder_name)

        if not qid:
            continue

        # 输入：上一阶段生成的匹配文件
        input_path = entity_dir / 'triple_sentence_match.json'
        # 输出：生成的 Prompt 文件
        output_path = output_root / f"{entity_folder_name}_prompt.jsonl"
        
        if not input_path.exists():
            continue

        logger.info(f"Processing entity: {entity_folder_name}")
        
        try:
            with open(input_path, "r", encoding="utf-8") as f:
                matched_triples = json.load(f)
            
            entity_prompts_count = 0
            prompts_to_save = []

            for triple_match_group in matched_triples:
                subject_label = triple_match_group.get("subject_label", "")
                predicate_label = triple_match_group.get("predicate_label", "")
                object_label = triple_match_group.get("object_label", "")
                predicate_definition = triple_match_group.get("predicate_description") or "No definition provided."
                
                for sentence_match in triple_match_group.get("matched_sentences", []):
                    sentence_text = sentence_match.get("sentence", "")
                    sentence_index = sentence_match.get("sentence_index", "N/A")
                    
                    user_query = user_query_template.format(
                        sentence_text=sentence_text,
                        subject_label=subject_label,
                        predicate_label=predicate_label,
                        object_label=object_label,
                        predicate_definition=predicate_definition
                    )
                    
                    prompts_to_save.append({
                        "triple_index": triple_match_group.get("triple_index"),
                        "sentence_index": sentence_index,
                        "user_query": user_query
                    })
                    entity_prompts_count += 1
            
            with open(output_path, 'w', encoding='utf-8') as f:
                for prompt in prompts_to_save:
                    f.write(json.dumps(prompt, ensure_ascii=False) + '\n')
            
            total_prompts_generated += entity_prompts_count
            update_match_stats_csv(qid, entity_prompts_count, csv_path)

        except Exception as e:
            logger.error(f"Failed to generate prompts for {entity_folder_name}: {e}", exc_info=True)

    logger.info(f"Finished. Total prompts: {total_prompts_generated}")

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="Generate prompts based on alignment results.")
    parser.add_argument("--category", type=str, required=True)
    parser.add_argument("--round", type=int, required=True)
    parser.add_argument("--entity_num", type=int, required=True)
    parser.add_argument("--part", type=int, default=1)
    args = parser.parse_args()

    # 路径构建
    ROOT_PATH = Path(__file__).parent
    SUB_DIR = f"{args.category}_round_{args.round}"
    PART_DIR = f"{args.category}_round_{args.round}_{args.entity_num}_part_{args.part}"
    BASE_WORKING_PATH = ROOT_PATH / SUB_DIR / PART_DIR

    LOG_DIR = BASE_WORKING_PATH / "logs"
    STATS_DIR = BASE_WORKING_PATH / "statistics"
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    STATS_DIR.mkdir(parents=True, exist_ok=True)

    LOG_FILE = LOG_DIR / "generate_prompts_global.log"
    STATS_CSV = STATS_DIR / "match_stats.csv"

    OUTPUT_ROOT = ROOT_PATH / "eval_prompt" / args.category / PART_DIR
    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)

    logging.basicConfig(
        level=logging.WARNING,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(LOG_FILE, mode='w', encoding='utf-8'),
            logging.StreamHandler()
        ]
    )
    logger = logging.getLogger(__name__)

    if not BASE_WORKING_PATH.exists():
        logger.error(f"Working directory not found: {BASE_WORKING_PATH}")
    else:
        generate_prompts(BASE_WORKING_PATH, STATS_CSV, OUTPUT_ROOT)