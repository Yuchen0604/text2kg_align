import os
import json
import random
from pathlib import Path
import sys

# ================= 配置参数 =================
ROOT_DIR = Path(r"C:\Users\yuche\Desktop\Wiki-S2T")
OUTPUT_DIR = ROOT_DIR / "eval_prompts"
CATEGORIES = ["album", "building", "business", "film", "human", "human_settlement", 
              "literary_work", "river"]

N_PER_CATEGORY = 100  
ROUND_NUMBER = 1     

SYSTEM_INSTRUCTION = r"""
You are a strict linguistic relation verification evaluator.

Your task is to determine whether a sentence linguistically supports a given triple.

Evaluate strictly based on the provided sentence and triple.
Do NOT use external knowledge.
Do NOT infer missing information.
If uncertain, choose "no".

### Decision Categories:

- direct yes:
The sentence expresses the relation and contains a lexical expression
that shares the same lexical root as the predicate label.

Examples:
- "born in" ↔ predicate: "place of birth"
- "birthplace" ↔ predicate: "place of birth"
- "founded" ↔ predicate: "founder"

- indirect yes:
The sentence expresses the relation, but there is NO shared lexical root
between the sentence expression and the predicate label.

Examples:
- "married to" ↔ predicate: "spouse"
- "now in the museum" ↔ predicate: "has works in the collection"
- "French scientist" ↔ predicate: "nationality"

- no:
The sentence does not linguistically express the relation.

### Decision Procedure:

Step 1 — Sentence Completeness and Argument Matching

If the sentence is incomplete or not a meaningful full sentence → Decision: no.

The subject and object must both appear exactly as written in the triple
(case-insensitive exact string match; no abbreviations, aliases, partial matches, or pronouns).

If the sentence is complete AND both subject and object exactly match → proceed to Step 2.
Otherwise → Decision: no.

Step 2 — Predicate Expression Check

Determine whether the sentence expresses the relation defined by the predicate.

If the relation is expressed AND there is shared lexical root overlap
between the sentence expression and the predicate label → Decision: direct yes.

If the relation is expressed BUT there is no shared lexical root overlap
→ Decision: indirect yes.

If the relation is not expressed or is contradicted → Decision: no.

Output Format (strict):

Decision: <direct yes / indirect yes / no>
Evidence: <exact supporting span(s); if none, write "(no supporting span)">
Argument: <1–2 concise sentences explaining the decision>
"""

def run_sampling(n_to_sample):
    if not ROOT_DIR.exists():
        print(f"错误: 找不到根目录 {ROOT_DIR}")
        return

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output_file_path = OUTPUT_DIR / f"round_{ROUND_NUMBER}_eval_prompt.jsonl"
    
    all_sampled_requests = []
    summary_report = []

    for cat in CATEGORIES:
        cat_dir = ROOT_DIR / f"{cat}_round_{ROUND_NUMBER}"
        if not cat_dir.exists():
            print(f"[跳过] 找不到目录: {cat_dir.name}")
            continue

        # 1. 搜集该类别下所有 Part 里的 align 目录
        align_dirs = list(cat_dir.glob("*_part_*/align"))
        
        # 2. 搜集所有潜在的实体文件夹 (Qxxx_...)
        all_entity_dirs = []
        for ad in align_dirs:
            # 获取 align 下的所有子目录
            all_entity_dirs.extend([d for d in ad.iterdir() if d.is_dir()])

        # 3. 核心逻辑：打乱实体顺序，确保随机性
        random.shuffle(all_entity_dirs)

        cat_sampled_count = 0
        for entity_dir in all_entity_dirs:
            if cat_sampled_count >= n_to_sample:
                break
            
            prompt_file = entity_dir / "evaluate_prompt.jsonl"
            
            # 4. 检查文件是否存在且不为空
            if prompt_file.exists() and prompt_file.stat().st_size > 0:
                try:
                    with open(prompt_file, 'r', encoding='utf-8') as f:
                        lines = [l.strip() for l in f if l.strip()]
                        if not lines:
                            continue
                        
                        # 随机抽取一行数据
                        data = json.loads(random.choice(lines))
                        
                        # 构造格式
                        entity_id = entity_dir.name.partition('_')[0]
                        request_key = f"{entity_id}|{data.get('triple_index', '0')}|{data.get('sentence_index', '0')}"
                        
                        gemini_request = {
                            "key": request_key,
                            "request": {
                                "system_instruction": {"parts": [{"text": SYSTEM_INSTRUCTION.strip()}]},
                                "contents": [{"parts": [{"text": data["user_query"]}]}],
                                "generation_config": {"temperature": 0.0}
                            }
                        }
                        all_sampled_requests.append(gemini_request)
                        cat_sampled_count += 1
                except Exception as e:
                    continue # 如果文件读取出错，尝试下一个实体

        summary_report.append(f"{cat}: {cat_sampled_count}/{n_to_sample}")

    # 5. 写入输出文件
    with open(output_file_path, 'w', encoding='utf-8') as f:
        for req in all_sampled_requests:
            f.write(json.dumps(req, ensure_ascii=False) + "\n")

    # 6. 统计报告
    print("\n" + "="*35)
    print(f"抽样报告 (Round {ROUND_NUMBER})")
    for item in summary_report:
        print(f" - {item}")
    print("="*35)
    print(f"最终总请求数: {len(all_sampled_requests)}")
    
    # 文件大小检查
    if output_file_path.exists():
        size_gb = output_file_path.stat().st_size / (1024**3)
        print(f"文件大小: {size_gb:.6f} GB")
        if size_gb > 2.0:
            print("\033[91mWARNING: FILE EXCEEDS 2GB\033[0m")

if __name__ == "__main__":
    # 获取参数：python script.py 10
    num = int(sys.argv[1]) if len(sys.argv) > 1 else N_PER_CATEGORY
    run_sampling(num)