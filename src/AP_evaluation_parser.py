import os
import json
import re
from collections import defaultdict
from pathlib import Path

def parse_llm_result(text):
    """Extract Q1, Q2, Q3, Evidence, Argument."""
    try:
        def find(pattern):
            m = re.search(pattern, text, re.DOTALL)
            return m.group(1).strip() if m else ""

        q1 = find(r"Q1:\s*(.*?)\s*(?:\n|$)")
        q2 = find(r"Q2:\s*(.*?)\s*(?:\n|$)")
        q3 = find(r"Q3:\s*(.*?)\s*(?:\n|$)")
        evidence = find(r"Evidence:\s*(.*?)\s*(?:\n|$)")
        argument = find(r"Argument:\s*(.*)")

        return q1, q2, q3, evidence, argument
    except Exception:
        return None


def main():
    PROJECT_ROOT = Path(__file__).parent.parent
    DATA_DIR = PROJECT_ROOT / "data-1"
    merged_root = DATA_DIR / "merged-data"
    out_dataset = DATA_DIR / "dataset-raw"
    out_parsed = DATA_DIR / "parsed_evaluation"
    log_folder = DATA_DIR / "logs"

    os.makedirs(out_dataset, exist_ok=True)
    os.makedirs(out_parsed, exist_ok=True)
    os.makedirs(log_folder, exist_ok=True)

    summary_log_path = os.path.join(log_folder, "parse_summary.log")
    error_log_path = os.path.join(log_folder, "parse_error.log")

    summary_log = []
    error_log = []

    for sub in os.listdir(merged_root):
        sub_path = os.path.join(merged_root, sub)
        if not os.path.isdir(sub_path):
            continue

        eval_path = os.path.join(sub_path, "evaluation_results.jsonl")
        triple_path = os.path.join(sub_path, "triple_sentence_match.json")

        if not os.path.exists(eval_path) or not os.path.exists(triple_path):
            continue

        # Load triple_sentence_match.json
        with open(triple_path, "r", encoding="utf-8") as f:
            triples_data = json.load(f)

        triple_lookup = {t["triple_index"]: t for t in triples_data}
        sentence_lookup = {
            t["triple_index"]: {s["sentence_index"]: s for s in t["matched_sentences"]}
            for t in triples_data
        }

        unified_items = []        # <-- final merged output
        dataset_sentences = defaultdict(lambda: {"sentence": "", "triples": []})

        total_lines = 0
        success_count = 0
        fail_count = 0

        # Read evaluation_results.jsonl
        with open(eval_path, "r", encoding="utf-8") as f:
            for line_num, line in enumerate(f, start=1):
                if not line.strip():
                    continue

                total_lines += 1

                # JSON decode
                try:
                    item = json.loads(line)
                except Exception as e:
                    fail_count += 1
                    error_log.append(
                        f"[{sub}] Line {line_num}: JSON decode error → {e}\nRaw: {line}\n"
                    )
                    continue

                triple_index = item.get("triple_index")
                sentence_index = item.get("sentence_index")
                llm_text = item.get("llm_result", "")

                parsed = parse_llm_result(llm_text)
                if parsed is None:
                    fail_count += 1
                    error_log.append(
                        f"[{sub}] Line {line_num}: Failed to parse llm_result\nllm_result: {llm_text}\n"
                    )
                    continue

                q1, q2, q3, evidence, argument = parsed
                success_count += 1
                valid_q2 = q2.strip().upper()

                t = triple_lookup.get(triple_index, {})
                sentence_obj = sentence_lookup.get(triple_index, {}).get(sentence_index, {})

                # ---------- unified merged record ----------
                unified_items.append({
                    "triple_index": triple_index,
                    "sentence_id": sentence_index,
                    "sentence": sentence_obj.get("sentence", ""),

                    "subject_label": t.get("subject_label", ""),
                    "subject_id": t.get("subject_id", ""),
                    "predicate_label": t.get("predicate_label", ""),
                    "predicate_id": t.get("predicate_id", ""),
                    "predicate_description": t.get("predicate_description", ""),
                    "object_label": t.get("object_label", ""),
                    "object_id": t.get("object_id", ""),

                    "llm_Q1": q1,
                    "llm_Q2": valid_q2,
                    "llm_Q3": q3,
                    "llm_Evidence": evidence,
                    "llm_Argument": argument
                })

                # --------------- dataset_raw (unchanged) ----------------
                if valid_q2 in {"A", "B"} and sentence_obj:
                    s_id = sentence_index
                    dataset_sentences[s_id]["sentence"] = sentence_obj.get("sentence", "")
                    dataset_sentences[s_id]["triples"].append({
                        "triple_index": triple_index,
                        "subject_label": t.get("subject_label", ""),
                        "subject_id": t.get("subject_id", ""),
                        "predicate_label": t.get("predicate_label", ""),
                        "predicate_id": t.get("predicate_id", ""),
                        "object_label": t.get("object_label", ""),
                        "object_id": t.get("object_id", ""),
                        "llm_Q2": valid_q2
                    })

        # --- dataset-raw output ---
        dataset_list = [
            {"sentence_id": sid, "sentence": info["sentence"], "triples": info["triples"]}
            for sid, info in dataset_sentences.items()
        ]

        with open(os.path.join(out_dataset, f"{sub}.json"), "w", encoding="utf-8") as f:
            json.dump(dataset_list, f, indent=2, ensure_ascii=False)

        # --- parsed_evaluation output (unified merged list) ---
        with open(os.path.join(out_parsed, f"{sub}.json"), "w", encoding="utf-8") as f:
            json.dump(unified_items, f, indent=2, ensure_ascii=False)

        summary_log.append(f"{sub}: total={total_lines}, success={success_count}, failed={fail_count}")
        print(f"Processed {sub}: success={success_count}, failed={fail_count}")

    # Write logs
    with open(summary_log_path, "w", encoding="utf-8") as f:
        f.write("\n".join(summary_log))

    with open(error_log_path, "w", encoding="utf-8") as f:
        f.write("\n".join(error_log))

    print("Logs saved.")


if __name__ == "__main__":
    main()
