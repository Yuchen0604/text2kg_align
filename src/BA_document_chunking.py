import os
import json
from pathlib import Path

# 路径设置
BASE_DIR = Path(__file__).resolve().parent.parent
ROOT = os.path.join(BASE_DIR, "data-1", "data-docs")
LOG_DIR = "logs"
os.makedirs(LOG_DIR, exist_ok=True)

def process_chunks(lines):
    """
    按行处理逻辑：拆分并过滤掉单词数少于 5 的行
    """
    raw_chunks = [line.strip() for line in lines if line.strip()]
    original_count = len(raw_chunks)
    
    # 过滤掉单词数 < 5 的块 (以空格拆分)
    final_chunks = [chunk for chunk in raw_chunks if len(chunk.split()) >= 5]
    
    filtered_count = original_count - len(final_chunks)
    return final_chunks, original_count, filtered_count

def main():
    log_lines = []
    log_lines.append(f"正在 {ROOT} 目录中开始按行分块并过滤")

    total_docs = 0
    total_original_chunks = 0
    total_filtered_chunks = 0
    total_final_chunks = 0

    # 遍历目录
    if not os.path.exists(ROOT):
        print(f"错误: 找不到目录 {ROOT}")
        return

    for folder in sorted(os.listdir(ROOT)):
        sub = os.path.join(ROOT, folder)
        if not os.path.isdir(sub):
            continue

        doc_file = os.path.join(sub, "document.txt")
        if not os.path.exists(doc_file):
            continue

        with open(doc_file, "r", encoding="utf8") as f:
            lines = f.readlines()

        # 执行新的分块和过滤逻辑
        chunks, orig_cnt, filt_cnt = process_chunks(lines)
        
        # 构造 JSON
        chunks_json = [{"id": i + 1, "text": chunk} for i, chunk in enumerate(chunks)]

        # 写入文件
        out_path = os.path.join(sub, "chunks.json")
        with open(out_path, "w", encoding="utf8") as fw:
            json.dump(chunks_json, fw, ensure_ascii=False, indent=2)

        # 记录当前文件夹日志
        name = folder.split("_", 1)[-1]
        log_lines.append(
            f"已处理 {name}: 原始块 {orig_cnt}, 过滤掉 {filt_cnt}, 最终保留 {len(chunks)}"
        )

        # 累加统计
        total_docs += 1
        total_original_chunks += orig_cnt
        total_filtered_chunks += filt_cnt
        total_final_chunks += len(chunks)

    # 总结日志
    log_lines.append("\n" + "="*50)
    log_lines.append("结构化分块总结")
    log_lines.append("="*50)
    log_lines.append(f"已处理的文档总数: {total_docs}")
    log_lines.append(f"总原始块数 (Original): {total_original_chunks}")
    log_lines.append(f"总过滤块数 (Filtered): {total_filtered_chunks}")
    log_lines.append(f"总最终块数 (Final):    {total_final_chunks}")
    log_lines.append(f"分块已保存到 '{ROOT}' 下各文件夹内的 'chunks.json'")

    # 写入日志文件
    log_path = os.path.join(LOG_DIR, "chungking_log.txt")
    with open(log_path, "w", encoding="utf8") as lf:
        lf.write("\n".join(log_lines))
    
    print(f"处理完成，日志已保存至 {log_path}")

if __name__ == "__main__":
    main()