import os
import shutil
import re
from pathlib import Path

# --- 配置路径 ---
# 假设脚本在 project-root 目录下运行
PROJECT_ROOT = Path(__file__).parent.parent
DATA_DOCS_PATH = PROJECT_ROOT / "data-2" / "data-docs"
DATA_TRIPLES_PATH = PROJECT_ROOT / "data-2" / "data-triples"
MERGED_DATA_PATH = PROJECT_ROOT / "data-2" / "merged-data"

def get_wikidata_id(folder_name: str) -> str | None:
    """从文件夹名称中提取 Wikidata ID (Qxxx)。"""
    match = re.match(r'^(Q\d+)_', folder_name)
    if match:
        return match.group(1)
    return None

def copy_folder_contents(src_dir: Path, dest_dir: Path):
    """
    将源文件夹 (src_dir) 的内容（文件和子目录）递归复制到
    目标文件夹 (dest_dir) 中。如果目标已存在，则覆盖文件。
    """
    print(f"    - 复制 {src_dir.name} 的内容...")
    os.makedirs(dest_dir, exist_ok=True) # 确保目标文件夹存在

    for item in os.listdir(src_dir):
        src_item = src_dir / item
        dest_item = dest_dir / item

        if src_item.is_dir():
            # 递归复制子目录，dirs_exist_ok=True 允许覆盖
            shutil.copytree(src_item, dest_item, dirs_exist_ok=True)
        else:
            # 复制文件
            shutil.copy2(src_item, dest_item) # copy2 保留元数据

def merge_data():
    """主合并逻辑。"""
    print(f"开始合并数据到: {MERGED_DATA_PATH}")

    # 1. 确保输出目录干净或存在
    if MERGED_DATA_PATH.exists():
        print("警告: 目标文件夹已存在。将清除并重建...")
        shutil.rmtree(MERGED_DATA_PATH)
    MERGED_DATA_PATH.mkdir(parents=True, exist_ok=True)

    # 2. 遍历 data-docs 文件夹
    doc_folders = [d for d in DATA_DOCS_PATH.iterdir() if d.is_dir()]
    
    if not doc_folders:
        print(f"在 {DATA_DOCS_PATH} 中未找到任何实体文件夹。操作取消。")
        return

    # 3. 遍历并合并每个实体
    for doc_dir in doc_folders:
        doc_folder_name = doc_dir.name
        qid = get_wikidata_id(doc_folder_name)

        if not qid:
            print(f"跳过文件夹 {doc_folder_name}：无法识别 Wikidata ID。")
            continue

        # 目标文件夹使用 data-docs 的完整名称
        target_dir = MERGED_DATA_PATH / doc_folder_name
        print(f"\n处理实体 {qid} -> 目标路径: {target_dir.name}")

        # A. 复制 data-docs 文件
        print("  - 复制文档数据...")
        copy_folder_contents(doc_dir, target_dir)

        # B. 查找匹配的 data-triples 文件夹
        # 在 data-triples 中查找以 QID 开头的文件夹
        triple_matches = [
            t for t in DATA_TRIPLES_PATH.iterdir()
            if t.is_dir() and t.name.startswith(f'{qid}_')
        ]

        if triple_matches:
            # 假设只有一个匹配项
            triple_dir = triple_matches[0]
            print(f"  - 找到匹配的三元组文件夹: {triple_dir.name}")
            
            # 复制 data-triples 的内容到目标文件夹
            # copy_folder_contents 会处理嵌套的 entity_log 文件夹
            copy_folder_contents(triple_dir, target_dir)
        else:
            print(f"  - 未在 {DATA_TRIPLES_PATH} 中找到匹配 {qid} 的三元组数据。")
    
    print("\n✅ 数据合并完成!")

if __name__ == '__main__':
    # 确保 data-docs 和 data-triples 路径存在
    if not DATA_DOCS_PATH.is_dir() or not DATA_TRIPLES_PATH.is_dir():
        print("错误: 找不到 'data-docs' 或 'data-triples' 目录。请确保脚本在 'project-root' 下运行。")
    else:
        merge_data()