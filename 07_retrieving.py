# usage: python 07_retrieving.py --job_name batches/xxxx

import json
import argparse
from pathlib import Path
from google import genai

# --- 1. 参数 ---
parser = argparse.ArgumentParser(description="Retrieve Gemini Batch Job results.")
parser.add_argument("--job_name", type=str, required=True, help="e.g., batches/xxxx")
args = parser.parse_args()

job_name = args.job_name
job_id = job_name.split("/")[-1]

ROOT_PATH = Path(__file__).parent.absolute()


def load_gemini_key(root_path: Path) -> str:
    config_path = root_path / "config.json"
    with open(config_path, 'r', encoding='utf-8') as f:
        config = json.load(f)
        return config.get("GEMINI_API_KEY")


# --- 2. 初始化 Client ---
api_key = load_gemini_key(ROOT_PATH)
client = genai.Client(api_key=api_key)

# --- 3. 获取并处理结果 ---
print(f"正在查询任务状态: {job_name}")
batch_job = client.batches.get(name=job_name)

if batch_job.state.name == 'JOB_STATE_SUCCEEDED':

    if batch_job.dest and batch_job.dest.file_name:
        result_file_name = batch_job.dest.file_name
        print(f"正在下载结果文件: {result_file_name}")

        file_content = client.files.download(file=result_file_name)

        # --- 输出路径与文件名 ---
        output_dir = ROOT_PATH / "gemini_job_result"
        output_dir.mkdir(parents=True, exist_ok=True)

        output_file_path = output_dir / f"batch_results_{job_id}.jsonl"
        with open(output_file_path, "wb") as f:
            f.write(file_content)

        print(f"文件已成功保存至: {output_file_path}")

    elif batch_job.dest and batch_job.dest.inlined_responses:
        print("Results are inline:")
        for i, inline_response in enumerate(batch_job.dest.inlined_responses):
            print(f"Response {i+1}:")
            if inline_response.response:
                try:
                    print(inline_response.response.text)
                except AttributeError:
                    print(inline_response.response)
            elif inline_response.error:
                print(f"Error: {inline_response.error}")
    else:
        print("No results found (neither file nor inline).")

else:
    print(f"Job did not succeed. Final state: {batch_job.state.name}")
    if batch_job.error:
        print(f"Error: {batch_job.error}")
