import time
import json
import argparse
from pathlib import Path
from google import genai


def load_gemini_key(root_path: Path) -> str:
    config_path = root_path / "config.json"
    with open(config_path, 'r', encoding='utf-8') as f:
        config = json.load(f)
        return config.get("GEMINI_API_KEY")


def main():
    parser = argparse.ArgumentParser(description="Check Gemini Batch Job status.")
    parser.add_argument("--job_name", type=str, required=True, help="e.g., batches/xxxx")
    args = parser.parse_args()

    # 1. 初始化
    ROOT_PATH = Path(__file__).parent.absolute()
    try:
        api_key = load_gemini_key(ROOT_PATH)
        client = genai.Client(api_key=api_key)
    except Exception as e:
        print(f"Error loading API Key: {e}")
        return

    job_name = args.job_name
    job_id = job_name.split("/")[-1]
    job_meta_path = ROOT_PATH / "gemini_job_record" / f"job_meta_{job_id}.json"

    with open(job_meta_path, "r", encoding="utf-8") as f:
        meta = json.load(f)

    submit_time = meta["submit_time_ts"]
    first_running_time = meta.get("first_running_time")



    completed_states = {
        'JOB_STATE_SUCCEEDED',
        'JOB_STATE_FAILED',
        'JOB_STATE_CANCELLED',
        'JOB_STATE_EXPIRED',
    }

    print(f"Polling status for job: {job_name}")

    batch_job = client.batches.get(name=job_name)
    while batch_job.state.name not in completed_states:
        print(f"Current state: {batch_job.state.name}")

        # ✅ 在这里捕获第一次 RUNNING
        if batch_job.state.name == "JOB_STATE_RUNNING" and first_running_time is None:
            first_running_time = time.time()
            meta["first_running_time"] = first_running_time

            with open(job_meta_path, "w", encoding="utf-8") as f:
                json.dump(meta, f, indent=2)

            print("First RUNNING state detected.")

        time.sleep(30)
        batch_job = client.batches.get(name=job_name)


    print(f"Job finished with state: {batch_job.state.name}")

    end_time = time.time()

    meta["end_time"] = end_time
    meta["elapsed_seconds"] = end_time - submit_time
    meta["elapsed_minutes"] = meta["elapsed_seconds"] / 60

    if first_running_time:
        meta["running_seconds"] = end_time - first_running_time
        meta["running_minutes"] = meta["running_seconds"] / 60

    with open(job_meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)

    print(f"Elapsed time: {meta['elapsed_minutes']:.2f} minutes")
    if "running_minutes" in meta:
        print(f"Running time: {meta['running_minutes']:.2f} minutes")



    if batch_job.state.name == 'JOB_STATE_FAILED':
        print(f"Error: {batch_job.error}")


if __name__ == "__main__":
    main()
