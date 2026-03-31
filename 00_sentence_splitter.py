#usage: python 00_sentence_splitter.py --category album --round_number 1 --entity_number 200 --part_number 9


import os
import json
import csv
import spacy
import argparse

nlp = spacy.load("en_core_web_sm")

# --- 修改 ROOT_DIR 定义，确保指向脚本所在的当前文件夹 ---
# 如果你的脚本就在 Wiki-S2T 目录下，用一次 dirname 即可
ROOT_DIR = os.path.dirname(os.path.abspath(__file__))

def load_entity_map():
    with open(ENTITY_PATH, "r", encoding="utf8") as f:
        data = json.load(f)

    out = {}
    for item in data:
        wikidata_id = item.get("wikidata_id")
        name = item.get("label")
        if wikidata_id:
            out[wikidata_id] = name
    return out


def get_wikidata_id_from_folder(folder_name):
    parts = folder_name.split("_")
    return parts[0] if parts else folder_name


def word_count(sentence):
    return len(sentence.split())


def convert_file(jsonl_path, wikidata_id, name, writer, log_file):
    print(f"  reading: {jsonl_path}")

    extracted = 0
    filtered = 0
    kept = 0

    results = []
    filtered_sentences = []

    base_dir = os.path.dirname(jsonl_path)
    filtered_file_path = os.path.join(base_dir, "filtered_sentences.txt")

    with open(jsonl_path, "r", encoding="utf8") as f:
        for line in f:
            obj = json.loads(line)
            chunk_id = obj.get("chunk_id", 0)
            paragraph = obj.get("output", "").strip()

            if not paragraph:
                continue

            doc = nlp(paragraph)

            for idx, sent in enumerate(doc.sents):
                sentence = sent.text.strip()
                extracted += 1

                if word_count(sentence) < 2:
                    filtered += 1
                    filtered_sentences.append(sentence)
                    continue

                kept += 1
                results.append({
                    "chunk_index": chunk_id,
                    "sentence_index": f"{chunk_id}_{idx}",
                    "sentence": sentence
                })

    # save filtered sentences
    with open(filtered_file_path, "w", encoding="utf8") as f:
        for s in filtered_sentences:
            f.write(s + "\n")

    # save kept sentences
    out_path = jsonl_path.replace("coref_result.jsonl", "sentences.jsonl")
    with open(out_path, "w", encoding="utf8") as f:
        for item in results:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")

    # log
    log_file.write(
        f"{wikidata_id} {name}: extracted {extracted}, filtered {filtered}, kept {kept}\n"
    )

    # statistics
    writer.writerow([wikidata_id, name, extracted, filtered, kept])

    print(f"  done: extracted {extracted}, filtered {filtered}, kept {kept}\n")


def main():
    parser = argparse.ArgumentParser(description="Process sentences based on category and round info.")
    parser.add_argument("--category", type=str, required=True, help="e.g. album")
    parser.add_argument("--round_number", type=str, required=True, help="e.g. 1")
    parser.add_argument("--entity_number", type=str, required=True, help="e.g. 200")
    parser.add_argument("--part_number", type=str, required=True, help="e.g. 1")
    
    args = parser.parse_args()

    cat = args.category
    rnd = args.round_number
    ent = args.entity_number
    part = args.part_number

    # 构造动态名称
    round_folder = f"{cat}_round_{rnd}"
    full_spec = f"{cat}_round_{rnd}_{ent}_part_{part}"
    entity_list_folder = f"{round_folder}_entity_lists"

    # 使用全局变量更新路径
    global DATA_DIR, LOG_PATH, STAT_DIR, ENTITY_PATH
    
    # 路径拼接逻辑
    DATA_DIR = os.path.join(ROOT_DIR, round_folder, full_spec, "data-docs")
    LOG_PATH = os.path.join(ROOT_DIR, round_folder, full_spec, "logs", "sentence_slicing.txt")
    STAT_DIR = os.path.join(ROOT_DIR, round_folder, full_spec, "statistics")
    ENTITY_PATH = os.path.join(ROOT_DIR, round_folder, entity_list_folder, f"{full_spec}.json")

    # 1. 检查实体文件是否存在
    if not os.path.exists(ENTITY_PATH):
        print(f"Error: Entity file NOT found at: {ENTITY_PATH}")
        return  # 直接停止

    # 2. 尝试加载实体映射
    try:
        entity_map = load_entity_map()
    except Exception as e:
        print(f"Error: Failed to load entity map. {e}")
        return

    # 确保目录存在
    os.makedirs(STAT_DIR, exist_ok=True)
    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)

    print(f"=== start sentence extraction for {full_spec} ===\n")

    if not os.path.exists(DATA_DIR):
        print(f"Error: DATA_DIR does not exist: {DATA_DIR}")
        return

    with open(LOG_PATH, "w", encoding="utf8") as log_file, \
         open(os.path.join(STAT_DIR, "sentence_stats.csv"), "w", newline="", encoding="utf8") as stat_file:

        writer = csv.writer(stat_file)
        writer.writerow(["wikidata_id", "name", "extracted", "filtered", "kept"])

        for sub in os.listdir(DATA_DIR):
            sub_path = os.path.join(DATA_DIR, sub)
            if not os.path.isdir(sub_path):
                continue

            wikidata_id = get_wikidata_id_from_folder(sub)
            name = entity_map.get(wikidata_id, "")

            print(f"processing entity: {wikidata_id}  name: {name}")

            jsonl_path = os.path.join(sub_path, "coref_result.jsonl")
            if not os.path.exists(jsonl_path):
                print("  coref_result.jsonl not found, skip\n")
                continue

            convert_file(jsonl_path, wikidata_id, name, writer, log_file)

    print("=== all done ===")


if __name__ == "__main__":
    main()