# usage: python .\05_submit_gemini_batch.py eval_prompts/800_eval_prompt.jsonl

import json
import argparse
import time
from pathlib import Path
from google import genai
from google.genai import types
import sys
import subprocess

# --- 配置 ---
MODEL_ID = "gemini-3-flash-preview" # 请根据实际可用模型调整
MODEL_ID = "gemini-2.0-flash"
MODEL_ID = "gemini-2.5-flash"
MODEL_ID = "gemini-2.5-flash-lite"

def load_gemini_key(root_path: Path) -> str:
    """从 config.json 加载 API Key"""
    config_path = root_path / "config.json"
    if not config_path.exists():
        raise FileNotFoundError(f"未找到配置文件: {config_path}")
    
    with open(config_path, 'r', encoding='utf-8') as f:
        config = json.load(f) 
        key = config.get("GEMINI_API_KEY")
        if not key:
            raise KeyError("config.json 中未找到 'GEMINI_API_KEY' 键")
        return key

def main():
    parser = argparse.ArgumentParser(description="Upload JSONL and start Gemini Batch Job via relative path.")
    # 只需要输入相对根目录的文件路径
    parser.add_argument("input_rel_path", type=str, help="Relative path to the jsonl file (e.g., eval_prompts/round_1_eval_prompt.jsonl)")
    args = parser.parse_args()

    # 1. 自动定位根目录和输入文件
    ROOT_PATH = Path(__file__).parent.absolute()
    input_file_path = ROOT_PATH / args.input_rel_path

    if not input_file_path.exists():
        print(f"错误: 找不到输入文件 {input_file_path}")
        return

    # 2. 智能提取元数据 (用于 Job 命名和记录)
    # 假设文件名格式为 round_1_eval_prompt.jsonl 或类似
    file_stem = input_file_path.stem
    # 尝试从文件名或路径中提取 category 和 round
    # 如果路径包含类别文件夹，取其名；否则标记为 general
    category = "eval_sampling" 
    for part in input_file_path.parts:
        if "_round_" in part:
            category = part.split("_round_")[0]
            break

    # 3. 初始化 Client
    try:
        api_key = load_gemini_key(ROOT_PATH)
        client = genai.Client(api_key=api_key)
        print(f"API Key 加载成功。根目录: {ROOT_PATH}")
    except Exception as e:
        print(f"加载 API Key 失败: {e}")
        return

    # 4. 上传文件
    # display_name 不允许有空格，使用下划线
    display_name = file_stem.replace(".", "_").replace("-", "_")
    
    print(f"正在上传文件: {input_file_path.name} ...")
    uploaded_file = client.files.upload(
        file=str(input_file_path),
        config=types.UploadFileConfig(
            display_name=display_name,
            mime_type='application/jsonl'
        )
    )
    print(f"文件上传成功。File URI: {uploaded_file.uri}")

    # 5. 提交批处理任务
    print(f"正在提交批处理任务 (模型: {MODEL_ID})...")
    batch_job = client.batches.create(
        model=MODEL_ID,
        src=uploaded_file.name,
        config=types.CreateBatchJobConfig(
            display_name=f"job_{display_name}"
        )
    )

    # 6. 记录 Job 信息
    job_id = batch_job.name.split("/")[-1]
    job_meta_dir = ROOT_PATH / "gemini_job_record"
    job_meta_dir.mkdir(parents=True, exist_ok=True)

    job_meta_path = job_meta_dir / f"job_meta_{job_id}.json"

    job_meta = {
        "job_name": batch_job.name,
        "job_id": job_id,
        "model_id": MODEL_ID,
        "input_file": str(args.input_rel_path),
        "category": category,
        "submit_time_str": time.strftime("%Y-%m-%d %H:%M:%S"),
        "submit_time_ts": time.time()
    }

    with open(job_meta_path, "w", encoding="utf-8") as f:
        json.dump(job_meta, f, indent=2, ensure_ascii=False)

    # 7. 输出结果
    print("-" * 50)
    print(f"任务提交成功！")
    print(f"任务 ID: {job_id}")
    print(f"任务名称: {batch_job.name}")
    print(f"元数据已保存至: {job_meta_path.relative_to(ROOT_PATH)}")
    print("-" * 50)


    # ROOT_PATH = Path(__file__).parent.absolute()
    monitor_script = ROOT_PATH / "06_monitor_job.py"

    print("Starting monitor script...")

    subprocess.Popen([
        sys.executable,
        str(monitor_script),
        "--job_name",
        batch_job.name
    ])

if __name__ == "__main__":
    main()