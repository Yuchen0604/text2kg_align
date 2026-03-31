# usage: python 01_match.py --category album --round 1 --entity_num 200 --part 9
# run bash in linux: for i in {2..10}; do python 01_match.py --category human --round 2 --entity_num 2000 --part $i; done
# run in windows: 2..10 | ForEach-Object { python 01_match.py --category human --round 2 --entity_num 2000 --part $_ }
import os
import json
import logging
import re
import csv
import argparse
from pathlib import Path

def get_wikidata_id(folder_name: str) -> str | None:
    """从文件夹名称中提取 Wikidata ID (Qxxx)。"""
    match = re.match(r'^(Q\d+)_', folder_name)
    if match:
        return match.group(1)
    return None

def write_stats_to_csv(stats_data: list[dict], csv_path: Path):
    """将汇总的统计数据写入 CSV 文件。"""
    if not stats_data:
        logger.info("没有统计数据可写入 CSV。")
        return

    fieldnames = [
        "wikidata_id",
        "name",
        "total triples",
        "triples with at least one match",
        "triples with zero matches",
        "triples with more than ten matches"
    ]

    try:
        csv_path.parent.mkdir(exist_ok=True, parents=True)
        with open(csv_path, 'w', newline='', encoding='utf-8') as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(stats_data)
        logger.info(f"\n✅ 成功将统计数据保存到: {csv_path}")
    except Exception as e:
        logger.error(f"写入统计 CSV 文件失败: {e}")

def match_triples_with_sentences(base_path: Path, stats_csv_path: Path):
    """
    遍历 data-triples 下的每个实体文件夹，匹配 data-docs 中的句子。
    支持文件夹名带有随机尾缀的情况（通过 QID_Name 前缀对齐）。
    """
    triples_root = base_path / "data-triples"
    docs_root = base_path / "data-docs"
    align_root = base_path / "align"

    if not triples_root.exists():
        logger.error(f"找不到三元组目录: {triples_root}")
        return

    # --- 1. 预扫描 data-docs 建立映射表 ---
    # 目的：处理类似 Q1744_Madonna_142056 这种带尾缀的文件夹
    docs_folder_map = {}
    if docs_root.exists():
        for d in docs_root.iterdir():
            if d.is_dir():
                parts = d.name.split('_')
                if len(parts) >= 2:
                    # 提取前缀 QID_Name (例如 Q1744_Madonna)
                    prefix = f"{parts[0]}_{parts[1]}"
                    docs_folder_map[prefix] = d

    logger.info(f"Starting matching. Triples: {triples_root}, Docs: {docs_root}")
    
    global_stats = []

    # --- 2. 遍历三元组目录 ---
    for entity_dir in triples_root.iterdir():
        if not entity_dir.is_dir():
            continue

        entity_folder_name = entity_dir.name # 例如: Q1744_Madonna_12345
        qid = get_wikidata_id(entity_folder_name)

        if not qid:
            logger.warning(f"Skipping folder {entity_folder_name}: Cannot parse QID.")
            continue

        # 计算当前三元组文件夹的前缀用于查找文档
        triple_parts = entity_folder_name.split('_')
        if len(triple_parts) < 2:
            continue
        entity_prefix = f"{triple_parts[0]}_{triple_parts[1]}"

        # 根据前缀从映射表中获取对应的文档路径
        target_docs_dir = docs_folder_map.get(entity_prefix)
        
        if not target_docs_dir:
            logger.warning(f"No matching docs folder found for prefix: {entity_prefix}. Skipping.")
            continue

        # --- 3. 设置输入输出文件路径 ---
        text_path = target_docs_dir / 'sentences.jsonl'
        triple_filename = f"{qid}_triples_filtered_manual.json"
        triple_path = entity_dir / triple_filename
        
        # 输出路径使用三元组文件夹的全名，以保证 align 目录下名称的一致性
        entity_output_dir = align_root / entity_folder_name
        output_path = entity_output_dir / "triple_sentence_match.json"
        no_match_output_path = entity_output_dir / "triples_no_match.json"

        if not (text_path.exists() and triple_path.exists()):
            logger.warning(f"Missing required files for {entity_prefix}. Skipping.")
            continue

        logger.info(f"Processing entity: {entity_folder_name} (Matched with docs in {target_docs_dir.name})")
        entity_output_dir.mkdir(exist_ok=True, parents=True)
        
        try:
            # 1. 读取三元组
            with open(triple_path, "r", encoding="utf-8") as f:
                triples = json.load(f)

            # 2. 读取句子
            sentence_entries = []
            with open(text_path, "r", encoding="utf-8") as f:
                for line in f:
                    try:
                        sentence_entries.append(json.loads(line.strip()))
                    except json.JSONDecodeError:
                        logger.error(f"Failed to parse JSON line in {text_path.name}")
            
            # 3. 匹配逻辑
            results = []
            triples_no_match = []
            count_at_least_one = 0
            count_zero_match = 0
            count_more_than_ten = 0

            for idx, triple in enumerate(triples):
                subject_label = triple.get("subject_label", "").strip()
                object_label = triple.get("object_label", "").strip()
                predicate_label = triple.get("predicate_label", "")

                if not subject_label or not object_label or subject_label.startswith('Q') or object_label.startswith('Q'):
                    count_zero_match += 1
                    triples_no_match.append(triple)
                    continue
                
                try:
                    subject_pattern = re.compile(r'\b' + re.escape(subject_label) + r'\b', re.IGNORECASE)
                    object_pattern = re.compile(r'\b' + re.escape(object_label) + r'\b', re.IGNORECASE)
                except re.error:
                    count_zero_match += 1
                    triples_no_match.append(triple)
                    continue

                matched_sentences = []
                for s in sentence_entries:
                    sentence_text = s["sentence"]

                    subject_matches = list(subject_pattern.finditer(sentence_text))
                    object_matches = list(object_pattern.finditer(sentence_text))

                    match = False

                    # case 1: subject == object
                    if subject_label.lower() == object_label.lower():
                        logger.warning(f"[SBJ==OBJ] Triple index {idx}: '{subject_label}'")
                        if len(subject_matches) >= 2:
                            match = True
                    else:
                        if subject_matches and object_matches:
                            match = True

                    if match:
                        matched_sentences.append({
                            "sentence_index": s.get("sentence_index"),
                            "sentence": sentence_text
                        })
                
                if matched_sentences:
                    count_at_least_one += 1
                    if len(matched_sentences) > 10:
                        count_more_than_ten += 1
                    
                    results.append({
                        "triple_index": idx,
                        **triple,
                        "matched_sentences": matched_sentences
                    })
                else:
                    count_zero_match += 1
                    triples_no_match.append(triple)

            # 4. 保存结果
            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump(results, f, indent=2, ensure_ascii=False)
            with open(no_match_output_path, 'w', encoding='utf-8') as f:
                json.dump(triples_no_match, f, indent=2, ensure_ascii=False)
            
            # 5. 收集统计数据
            total_triples = len(triples)
            # 这里的 entity_name 仅用于 CSV 统计，去掉前缀 QID_ 即可
            entity_name = entity_prefix.split('_', 1)[1] if '_' in entity_prefix else entity_prefix

            global_stats.append({
                "wikidata_id": qid,
                "name": entity_name,
                "total triples": total_triples,
                "triples with at least one match": count_at_least_one,
                "triples with zero matches": count_zero_match,
                "triples with more than ten matches": count_more_than_ten,
            })

        except Exception as e:
            logger.error(f"Failed to process {entity_folder_name}: {e}", exc_info=True)

    # 最后写入 CSV
    write_stats_to_csv(global_stats, stats_csv_path)

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="Match triples with sentences based on category and round.")
    parser.add_argument("--category", type=str, required=True, help="e.g., human")
    parser.add_argument("--round", type=int, required=True, help="e.g., 2")
    parser.add_argument("--entity_num", type=int, required=True, help="e.g., 2000")
    parser.add_argument("--part", type=int, default=1, help="e.g., 1")
    
    args = parser.parse_args()

    # 1. 构建基础路径
    # 结构: root / {category}_round_{round} / {category}_round_{round}_{entity_num}_part_{part}
    ROOT_PATH = Path(__file__).parent
    SUB_DIR_NAME = f"{args.category}_round_{args.round}"
    PART_DIR_NAME = f"{args.category}_round_{args.round}_{args.entity_num}_part_{args.part}"
    
    BASE_WORKING_PATH = ROOT_PATH / SUB_DIR_NAME / PART_DIR_NAME

    # 2. 设置 Log 和 CSV 路径
    LOG_DIR = BASE_WORKING_PATH / "logs"
    STATS_DIR = BASE_WORKING_PATH / "statistics"
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    STATS_DIR.mkdir(parents=True, exist_ok=True)

    LOG_FILE = LOG_DIR / "match_data_global.log"
    STATS_CSV = STATS_DIR / "match_stats.csv"

    # 3. 配置 Logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(LOG_FILE, mode='w', encoding='utf-8'),
            logging.StreamHandler()
        ]
    )
    logger = logging.getLogger(__name__)

    # 4. 运行匹配
    if not BASE_WORKING_PATH.exists():
        logger.error(f"工作目录不存在: {BASE_WORKING_PATH}")
    else:
        match_triples_with_sentences(BASE_WORKING_PATH, STATS_CSV)