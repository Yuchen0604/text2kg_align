import os
import json
import logging
import re
import csv
from pathlib import Path

# 设置全局 logging，将日志同时输出到文件和控制台
LOG_FILE_PATH = Path(__file__).parent.parent / "data-2" / "logs" / "match_data_global.log"
LOG_FILE_PATH.parent.mkdir(exist_ok=True) # 确保 logs 目录存在

# CSV 统计文件路径
STATS_CSV_PATH = Path(__file__).parent.parent / "data-2" / "statistics" / "match_stats.csv"
STATS_CSV_PATH.parent.mkdir(exist_ok=True) # 确保 statistics 目录存在

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(LOG_FILE_PATH, mode='w', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

def get_wikidata_id(folder_name: str) -> str | None:
    """从文件夹名称中提取 Wikidata ID (Qxxx)。"""
    # 匹配文件夹名开头的 Q + 数字
    match = re.match(r'^(Q\d+)_', folder_name)
    if match:
        return match.group(1)
    return None

def write_stats_to_csv(stats_data: list[dict]):
    """将汇总的统计数据写入 CSV 文件。"""
    if not stats_data:
        logger.info("没有统计数据可写入 CSV。")
        return

    # 定义 CSV 文件的列名
    fieldnames = [
        "wikidata_id",
        "name",
        "total triples",
        "triples with at least one match",
        "triples with zero matches",
        "triples with more than ten matches"
    ]

    try:
        with open(STATS_CSV_PATH, 'w', newline='', encoding='utf-8') as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(stats_data)
        logger.info(f"\n✅ 成功将统计数据保存到: {STATS_CSV_PATH}")
    except Exception as e:
        logger.error(f"写入统计 CSV 文件失败: {e}")

def match_triples_with_sentences(root_dir: Path):
    """
    遍历 root_dir 下的每个实体文件夹，查找句子中同时包含
    三元组 (triple) 的 subject 和 object 标签的匹配项。
    
    Args:
        root_dir: 包含所有实体子文件夹（即 merged-data）的路径。
    """
    logger.info(f"Starting matching triples to sentences in: {root_dir}")
    
    # 用于收集全局统计数据的列表
    global_stats = []

    for entity_dir in root_dir.iterdir():
        if not entity_dir.is_dir():
            continue

        entity_id_full = entity_dir.name # 例如: Q997_Andrei_Sakharov_2786
        qid = get_wikidata_id(entity_id_full)

        if not qid:
            logger.warning(f"Skipping folder {entity_id_full}: Cannot parse Wikidata ID (QID).")
            continue

        # --- 输入文件路径 ---
        text_path = entity_dir / 'sentences.jsonl'
        triple_filename = f"{qid}_triples_filtered_manual.json"
        triple_path = entity_dir / triple_filename
        
        # --- 输出文件路径 ---
        output_dir = entity_dir 
        output_path = output_dir / "triple_sentence_match.json"
        no_match_output_path = output_dir / "triples_no_match.json" # <--- 新增零匹配输出路径

        if not (text_path.exists() and triple_path.exists()):
            logger.warning(f"Missing required input files for {entity_id_full}: {text_path.name} or {triple_path.name}, skipping.")
            continue

        logger.info(f"\nProcessing entity: {entity_id_full} (QID: {qid})")
        os.makedirs(output_dir, exist_ok=True)
        
        try:
            # 1. 读取三元组 (标准 JSON)
            with open(triple_path, "r", encoding="utf-8") as f:
                triples = json.load(f)

            # 2. 读取句子 (JSONL 格式)
            sentence_entries = []
            with open(text_path, "r", encoding="utf-8") as f:
                for line in f:
                    try:
                        sentence_entries.append(json.loads(line.strip()))
                    except json.JSONDecodeError:
                        logger.error(f"Failed to parse JSON line in {text_path.name}: {line.strip()}")
            
            logger.info(f"Loaded {len(triples)} triples and {len(sentence_entries)} sentences.")

            # 3. 匹配逻辑
            results = []
            triples_no_match = [] # <--- 初始化零匹配列表
            count_at_least_one = 0
            count_zero_match = 0
            more_than_10_matches_indices = [] # 记录匹配超过 10 个句子的三元组索引

            for idx, triple in enumerate(triples):
                subject_label = triple.get("subject_label", "").strip()
                object_label = triple.get("object_label", "").strip()
                predicate_label = triple.get("predicate_label", "")

                # 确保 subject 和 object 标签非空，且不应为 QID 本身（通常是错误数据）
                if not subject_label or not object_label or subject_label.startswith('Q') or object_label.startswith('Q'):
                    logger.warning(f"Triple index {idx} has invalid subject/object label: S='{subject_label}', O='{object_label}'. Skipping.")
                    count_zero_match += 1
                    triples_no_match.append(triple) # <--- 零匹配，加入列表
                    continue
                
                # --- 为 subject 和 object 创建带有单词边界的正则表达式模式 ---
                try:
                    subject_pattern = re.compile(r'\b' + re.escape(subject_label) + r'\b', re.IGNORECASE)
                    object_pattern = re.compile(r'\b' + re.escape(object_label) + r'\b', re.IGNORECASE)
                except re.error as e:
                    logger.error(f"Failed to compile regex pattern for Triple index {idx} (S='{subject_label}', O='{object_label}'): {e}")
                    count_zero_match += 1
                    triples_no_match.append(triple) # <--- 零匹配，加入列表
                    continue

                # 执行精确且不区分大小写的整词匹配
                matched_sentences = []
                for s in sentence_entries:
                    sentence_text = s["sentence"]
                    
                    is_subject_present = bool(subject_pattern.search(sentence_text))
                    is_object_present = bool(object_pattern.search(sentence_text))
                    
                    if is_subject_present and is_object_present:
                        matched_sentences.append({
                            "sentence_index": s.get("sentence_index"),
                            "sentence": sentence_text,
                            # "chunk_index": s.get("chunk_index")
                        })
                
                # 统计和保存结果
                if matched_sentences:
                    count_at_least_one += 1
                    
                    if len(matched_sentences) > 10:
                        more_than_10_matches_indices.append(idx)
                    
                    result = {
                        "triple_index": idx,
                        "subject_id": triple.get("subject_id"),
                        "subject_label": subject_label,
                        "predicate_id": triple.get("predicate_id"),
                        "predicate_label": predicate_label,
                        "predicate_description": triple.get("predicate_description"),
                        "object_id": triple.get("object_id"),
                        "object_label": object_label,
                        "matched_sentences": matched_sentences
                    }
                    results.append(result)
                else:
                    count_zero_match += 1
                    triples_no_match.append(triple) # <--- 零匹配，加入列表

            # 4. 保存结果和日志总结
            # 4.1 保存匹配结果
            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump(results, f, indent=2, ensure_ascii=False)

            # 4.2 保存零匹配结果
            with open(no_match_output_path, 'w', encoding='utf-8') as f:
                json.dump(triples_no_match, f, indent=2, ensure_ascii=False)
            logger.info(f"Saved {len(triples_no_match)} zero-match triples to {no_match_output_path.name}")
            
            # 4.3 统计和日志
            total_triples = len(triples)
            count_more_than_ten = len(more_than_10_matches_indices)
            
            # 提取实体名称 (去掉 QID_ 和 结尾的 _数字)
            entity_name = entity_id_full.split('_', 1)[1].rsplit('_', 1)[0].replace('_', ' ')

            # 更新日志
            logger.info(f"--- Summary for {entity_id_full} ---")
            logger.info(f"Total triples processed: {total_triples}")
            logger.info(f"Triples with at least one match: {count_at_least_one} ({count_at_least_one / total_triples:.2%})")
            logger.info(f"Triples with zero matches: {count_zero_match} ({count_zero_match / total_triples:.2%})")
            logger.info(f"Triples with more than ten matches: {count_more_than_ten} ({count_more_than_ten / total_triples:.2%})")
            logger.info(f"Saved {len(results)} matched triples to {output_path}")

            # 收集统计数据
            global_stats.append({
                "wikidata_id": qid,
                "name": entity_name,
                "total triples": total_triples,
                "triples with at least one match": count_at_least_one,
                "triples with zero matches": count_zero_match,
                "triples with more than ten matches": count_more_than_ten,
            })

        except Exception as e:
            logger.error(f"Failed to process {entity_id_full}: {e}", exc_info=True)

    # 5. 在所有实体处理完后，写入 CSV
    write_stats_to_csv(global_stats)


if __name__ == '__main__':
    # 假设脚本在 src 目录下，merged-data 在 project-root 目录下
    PROJECT_ROOT = Path(__file__).parent.parent
    MERGED_DATA_PATH = PROJECT_ROOT / "data-2" / "merged-data"
    
    if not MERGED_DATA_PATH.is_dir():
        logger.error(f"错误: 找不到 'merged-data' 目录。请确认您已运行上一个合并脚本，且该目录位于 {PROJECT_ROOT} 下。")
    else:
        match_triples_with_sentences(MERGED_DATA_PATH)