import json
import logging
import time
from pathlib import Path
from typing import Optional, List

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

# -----------------------------
# Config
# -----------------------------
DOCS_ROOT = "data-docs"
PROMPTS_JSON_FILENAME = "coref_prompts.json"
RESULTS_JSONL_FILENAME = "coref_result.jsonl"
CONFIG_FILENAME = "config.json"

LOG_DIR = "logs"
LOG_FILE_NAME = "coref_processor.log"

MAX_RETRIES = 5


# -----------------------------
# Utilities
# -----------------------------
def to_path(x) -> Path:
    return x if isinstance(x, Path) else Path(x)


def ensure_log_dir():
    Path(LOG_DIR).mkdir(exist_ok=True)
    logging.basicConfig(
        filename=f"{LOG_DIR}/{LOG_FILE_NAME}",
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
    )


class NormalizedSentence(BaseModel):
    normalized_sentence: str


def load_api_key() -> Optional[str]:
    config_path = Path(CONFIG_FILENAME)
    if not config_path.exists():
        print(f"❌ Error: config.json not found in root directory")
        return None

    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
        return config.get("GEMINI_API_KEY")
    except Exception as e:
        print(f"❌ Error reading config.json: {e}")
        return None

CHECKPOINT_FILE = "coref_checkpoint.json"


def load_checkpoint():
    path = Path(CHECKPOINT_FILE)
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except:
        return {}


def save_checkpoint(data):
    Path(CHECKPOINT_FILE).write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )


def is_processed(cp, folder, chunk_id):
    return cp.get("processed", {}).get(folder, []) and chunk_id in cp["processed"][folder]


def mark_processed(cp, folder, chunk_id):
    cp.setdefault("processed", {}).setdefault(folder, [])
    if chunk_id not in cp["processed"][folder]:
        cp["processed"][folder].append(chunk_id)
    save_checkpoint(cp)

# -----------------------------
# Main
# -----------------------------
def coreference_resolution():
    ensure_log_dir()

    api_key = load_api_key()
    if not api_key:
        print("❌ Cannot load API key, exit.")
        return

    client = genai.Client(api_key=api_key)

    docs_root = Path(DOCS_ROOT)

    SYSTEM_PROMPT = (
        "You are a sophisticated text normalization and structured extraction engine. "
        "Your primary goal is to resolve coreferences related to the Main Entity and output a JSON array of sentences. "
        "The output MUST strictly match the provided JSON schema, containing only the 'normalized_sentence' key in the array items."
    )

    total_prompts = 0
    total_responses = 0

    start_time = time.time()

    print("🚀 Start processing...\n")

    # walk subfolders
    for folder in docs_root.iterdir():
        if not folder.is_dir():
            continue

        prompts_file = folder / PROMPTS_JSON_FILENAME
        results_file = folder / RESULTS_JSONL_FILENAME

        if not prompts_file.exists():
            continue

        print(f"📂 Folder: {folder.name}")
        logging.info(f"Processing folder {folder.name}")

        try:
            prompts = json.loads(prompts_file.read_text(encoding="utf-8"))
        except Exception as e:
            logging.error(f"Failed to read {prompts_file} error={e}")
            continue

        if isinstance(prompts, dict):
            prompts = [prompts]

        for entry in prompts:
            prompt = entry.get("prompt")
            chunk_id = entry.get("chunk_id")

            if is_processed(checkpoint, folder.name, chunk_id):
                print(f"   ↷ skipped chunk_id {chunk_id} already processed")
                continue

            if not prompt:
                print(f"⚠ chunk_id {chunk_id} has no prompt, skip.")
                continue

            total_prompts += 1

            response_text = None

            # retrying
            for attempt in range(1, MAX_RETRIES + 1):
                print(f"[{chunk_id}] → sending prompt... attempt {attempt}")

                try:
                    response = client.models.generate_content(
                        model="gemini-2.5-flash",
                        contents=prompt,
                        config=types.GenerateContentConfig(
                            system_instruction=SYSTEM_PROMPT,
                            response_mime_type="application/json",
                            response_json_schema={
                                "type": "array",
                                "items": NormalizedSentence.model_json_schema(),
                            },
                        ),
                    )
                    response_text = response.text
                    break

                except Exception as e:
                    print(f"   ⚠ model failed: {e}")
                    time.sleep(attempt * 1)

            if not response_text:
                print(f"   ❌ failed after retries, skip.")
                logging.error(f"Model failed after retries chunk_id={chunk_id}")
                continue

            # preview the model response first 80 chars
            preview = response_text[:80].replace("\n", " ")
            print(f"   ✓ response preview: {preview}")


            try:
                raw_list = json.loads(response_text)
                resolved_list = [
                    NormalizedSentence.model_validate(item).model_dump()
                    for item in raw_list
                ]
            except Exception as e:
                print(f"   ❌ JSON parse failed: {e}")
                logging.error(f"JSON parse failed chunk_id={chunk_id} error={e}")
                continue

            total_responses += 1

            result_obj = {
                "chunk_id": chunk_id,
                "resolved": resolved_list,
            }

            with results_file.open("a", encoding="utf-8") as f:
                f.write(json.dumps(result_obj, ensure_ascii=False) + "\n")
            mark_processed(checkpoint, folder.name, chunk_id)

            print(f"   ✓ written to {RESULTS_JSONL_FILENAME}")

        print("")

    # -----------------------------
    # Summary
    # -----------------------------
    elapsed = time.time() - start_time

    print("🎉 All done.")
    print(f"📊 Total prompts sent: {total_prompts}")
    print(f"📨 Total responses received: {total_responses}")
    print(f"⏱ Total time: {elapsed:.2f} seconds")

    logging.info(f"Total prompts: {total_prompts}")
    logging.info(f"Total responses: {total_responses}")
    logging.info(f"Total time: {elapsed:.2f} seconds")

    print("\n👉 See logs in logs/coref_processor.log")


# -----------------------------
# Entry
# -----------------------------
if __name__ == "__main__":
    checkpoint = load_checkpoint()
    coreference_resolution()
