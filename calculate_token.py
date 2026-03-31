import json
from pathlib import Path

# --- 配置区域 ---
# 替换为你的 JSONL 文件路径
JSONL_FILE_PATH = Path(r"C:\Users\yuche\Desktop\Text2KG-DB\V5\gemini_job_result\batch_results_48qbvkpephi29rbzpo2pilazxdqm5cbtwsjb.jsonl")

# Gemini 2.0 Flash 价格 (每百万 Token)
# 注意：Batch 任务通常有 50% 折扣，这里按折后价计算
PRICE_INPUT_PER_1M = 0.50 * 0.5  # 折后 $0.05
PRICE_OUTPUT_PER_1M = 3 * 0.5 # 折后 $0.20

def analyze_token_usage(file_path: Path):
    total_input_tokens = 0
    total_output_tokens = 0
    request_count = 0
    
    if not file_path.exists():
        print(f"错误: 找不到文件 {file_path}")
        return

    with open(file_path, 'r', encoding='utf-8') as f:
        for line in f:
            if not line.strip():
                continue
            
            try:
                data = json.loads(line)
                # 提取 usageMetadata
                # 结构: response -> usageMetadata
                usage = data.get("response", {}).get("usageMetadata", {})
                
                input_tokens = usage.get("promptTokenCount", 0)
                output_tokens = usage.get("candidatesTokenCount", 0)
                
                total_input_tokens += input_tokens
                total_output_tokens += output_tokens
                request_count += 1
            except Exception as e:
                print(f"解析某行数据时出错: {e}")

    if request_count == 0:
        print("文件中没有有效的请求数据。")
        return

    # --- 计算统计数据 ---
    avg_input = total_input_tokens / request_count
    avg_output = total_output_tokens / request_count
    
    # 计算价格
    cost_input = (total_input_tokens / 1_000_000) * PRICE_INPUT_PER_1M
    cost_output = (total_output_tokens / 1_000_000) * PRICE_OUTPUT_PER_1M
    total_cost = cost_input + cost_output
    avg_cost = total_cost / request_count

    # --- 打印结果 ---
    print("-" * 40)
    print(f"📊 批处理任务统计报告")
    print("-" * 40)
    print(f"总请求数:       {request_count}")
    print(f"总输入 Tokens:  {total_input_tokens}")
    print(f"总输出 Tokens:  {total_output_tokens}")
    print(f"总 Token 数:    {total_input_tokens + total_output_tokens}")
    print("-" * 20)
    print(f"平均单次输入:   {avg_input:.2f} tokens")
    print(f"平均单次输出:   {avg_output:.2f} tokens")
    print("-" * 20)
    print(f"预估总费用:     ${total_cost:.6f}")
    print(f"平均单次费用:   ${avg_cost:.6f}")
    print("-" * 40)

if __name__ == "__main__":
    analyze_token_usage(JSONL_FILE_PATH)