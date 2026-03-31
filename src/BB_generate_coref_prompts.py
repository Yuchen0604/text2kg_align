import os
import json
import logging
from typing import List, Dict, Any, Optional
from pathlib import Path

# --- Configuration ---
# 输入目录
BASE_DIR = Path(__file__).resolve().parent.parent
DOCS_ROOT = os.path.join(BASE_DIR, "data-1", "data-docs")
CHUNKS_JSON_FILENAME = "chunks.json"
# 输出文件
PROMPTS_JSON_FILENAME = "coref_prompts.json" 
# 实体列表文件，用于获取准确的实体名称
ENTITY_LIST_FILENAME = "entity_list_part_1.json" 
# 日志文件配置
LOG_FILE_NAME = "coref_prompt_generator.log"
LOG_DIR = "logs"
# --- End Configuration ---

def setup_logging(root_dir: Path):
    """配置日志，输出到 root_dir/logs/ 文件夹下的文件。"""
    log_path = root_dir / LOG_DIR
    log_path.mkdir(exist_ok=True)
    
    log_file = log_path / LOG_FILE_NAME
    
    # 移除旧的 handler，避免重复日志
    for handler in logging.root.handlers[:]:
        logging.root.removeHandler(handler)

    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(log_file, encoding='utf-8'),
            logging.StreamHandler() # 保持终端输出
        ]
    )

# --- 核心 Prompt 模板 (English) ---
PROMPT_TEMPLATE = """
**TASK: Subject Normalization (Coreference Resolution)**

**Main Entity Full Name:** {main_entity_name}

**Content Chunk:**
{content_block}

**Instructions:**
1.  Your goal is to transform the text into a fully disambiguated version where the primary subject of every statement is explicitly anchored to a specific entity name, ensuring an extraction engine can identify the Subject without needing surrounding context.
2.  **Core Coreference Constraint (CRITICAL):** For every sentence, identify the **first** nominal or pronominal reference (e.g., "he," "his," "the general," "the group") that refers to the main entity ({main_entity_name}) or its defined attributes (e.g., "his parents").
3.  **Replacement Rule:** Replace this first reference with the **normalized full name or attribute phrase**.
    * *Example 1 (Pronoun):* "He was born..." -> "{main_entity_name} was born..."
    * *Example 2 (Attribute):* "His father was a justice..." -> "{main_entity_name}'s father was a justice..."
4.  **Preservation Rule:** Leave all subsequent pronouns (e.g., "he," "his") within the same sentence **unaltered** to maintain natural language flow.
5.  **Output Format:** You must output the **entire resolved paragraph as a single block of plain text**. Ensure the original sentence order and paragraph structure are preserved.
"""

def load_entity_map(root_p: Path) -> Dict[str, str]:
    """读取 entity_list.json 并创建 QID 到 name 的映射表。"""
    dict_path = root_p / ENTITY_LIST_FILENAME
    qid_to_name = {}
    
    if not dict_path.exists():
        logging.error("实体列表文件未找到: %s", str(dict_path))
        return qid_to_name
    
    try:
        entity_data = json.loads(dict_path.read_text(encoding="utf-8"))
        if not isinstance(entity_data, list):
             # 确保数据是列表，即使只有一个对象
            entity_data = [entity_data]
            
        for ent in entity_data:
            wid = ent.get("wikidata_id")
            name = ent.get("name")
            if wid and name:
                qid_to_name[wid] = name
    except Exception as e:
        logging.error("读取或解析 %s 失败: %s", ENTITY_LIST_FILENAME, e)
    
    return qid_to_name

def generate_coref_prompts():
    """
    遍历 data-docs 目录下的所有实体文件夹，读取 chunks.json，
    并为每个内容块生成 coref_prompts.json 文件。
    """
    root_p = Path('.') # 假设脚本在根目录下运行
    setup_logging(root_p)
    
    # 1. 加载 QID 到 Name 的映射
    qid_to_name_map = load_entity_map(root_p)
    
    if not qid_to_name_map:
        logging.error("无法加载实体名称映射表，退出。")
        return

    docs_root_p = root_p / DOCS_ROOT
    if not docs_root_p.is_dir():
        logging.error("文档输入目录 '%s' 未找到。请检查路径。", DOCS_ROOT)
        return

    processed_chunks_count = 0
    generated_files_count = 0
    
    logging.info("开始生成主体规范化 Prompt 文件...")

    # 递归查找所有 chunks.json 文件
    # 使用 rglob 查找，以适应您之前的 rglob 模式
    candidate_files = list(docs_root_p.rglob(f"*/{CHUNKS_JSON_FILENAME}"))

    if not candidate_files:
        logging.warning("未找到任何 %s 文件。", CHUNKS_JSON_FILENAME)
        return

    for chunk_file in candidate_files:
        
        entity_folder_path = chunk_file.parent
        folder_name = entity_folder_path.name
        
        # 提取 Wikidata QID 作为查找键
        try:
            wid = folder_name.split("_")[0]
        except IndexError:
            logging.warning("文件夹名格式错误 %s，跳过。", folder_name)
            continue
        
        # 2. 根据 QID 查找准确的实体名称
        main_entity_name = qid_to_name_map.get(wid)
        
        if not main_entity_name:
            logging.warning("实体名称在 %s 中未找到 QID: %s，跳过。", ENTITY_LIST_FILENAME, wid)
            continue

        # 3. 设置输出文件路径
        out_file = entity_folder_path / PROMPTS_JSON_FILENAME
        
        try:
            # 4. 读取分块文件 (新结构: [{"id": 1, "text": "..."}])
            chunks: List[Dict[str, Any]] = json.loads(chunk_file.read_text(encoding="utf-8"))
        except Exception as e:
            logging.error("读取分块文件 %s 失败: %s", chunk_file.name, e)
            continue

        prompts_to_save = []
        
        # 5. 遍历分块并生成 Prompt
        for chunk in chunks:
            # 使用 'text' 字段作为内容，并假设所有块都是内容块
            content = chunk.get('text', '').strip()
            chunk_id = chunk.get('id')
            
            if not content:
                continue

            # 替换 Prompt 模板中的占位符
            prompt_content = PROMPT_TEMPLATE.format(
                main_entity_name=main_entity_name,
                content_block=content
            )
            
            prompts_to_save.append({
                "chunk_id": chunk_id, # 使用新的 id 字段作为追踪标识符
                "prompt": prompt_content,
                # 不再包含 chunk_type 或 section_title
            })
            processed_chunks_count += 1
            
        # 6. 写入 Prompt 文件
        if prompts_to_save:
            try:
                out_file.write_text(json.dumps(prompts_to_save, ensure_ascii=False, indent=2), encoding="utf-8")
                logging.info("已为实体 %s 保存 %d 个 Prompt 到 %s", main_entity_name, len(prompts_to_save), out_file.name)
                generated_files_count += 1
            except Exception as e:
                logging.error("写入 Prompt 文件 %s 失败: %s", out_file.name, e)


    logging.info("=" * 50)
    logging.info("Prompt 生成总结")
    logging.info("已处理的总内容块数: %d", processed_chunks_count)
    logging.info("已生成 Prompt 文件数: %d", generated_files_count)
    logging.info("Prompt 文件已保存到每个实体文件夹内的 '%s' 文件中。", PROMPTS_JSON_FILENAME)

if __name__ == "__main__":
    generate_coref_prompts()