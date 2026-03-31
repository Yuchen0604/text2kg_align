import os
import json
from pathlib import Path
from typing import Optional, List
from openai import OpenAI, APIError
from pydantic import BaseModel, Field

# --- 配置常量 ---
PROJECT_ROOT = Path(__file__).parent.parent
CONFIG_FILENAME = "config.json"
LLM_MODEL = "gpt-4.1-nano-2025-04-14"

# --- Pydantic 模型定义 ---
class Step(BaseModel):
    """数学解题过程中的一个步骤。"""
    explanation: str = Field(description="详细解释此步骤中执行的操作。")
    output: str = Field(description="此步骤后的代数或数值结果。")

class MathReasoning(BaseModel):
    """完整的数学推理结果，包含所有步骤和最终答案。"""
    steps: List[Step]
    final_answer: str = Field(description="问题的最终数值答案。")

# --- 辅助函数：密钥加载 ---
def load_api_key() -> Optional[str]:
    """
    优先从环境变量 OPENAI_API_KEY 加载，如果失败则尝试从 config.json 加载。
    """
    # 1. 尝试从环境变量获取
    api_key = os.getenv("OPENAI_API_KEY")
    if api_key:
        print("✅ 尝试从环境变量 OPENAI_API_KEY 加载密钥...")
        return api_key

    # 2. 尝试从 config.json 文件加载
    config_path = PROJECT_ROOT / CONFIG_FILENAME
    if not config_path.exists():
        print(f"❌ 错误: 环境变量和配置文件 {CONFIG_FILENAME} 均未找到。")
        return None

    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
        file_key = config.get("OPENAI_API_KEY")
        if file_key:
            print(f"✅ 尝试从配置文件 {CONFIG_FILENAME} 加载密钥...")
        else:
            print(f"❌ 错误: 在 {CONFIG_FILENAME} 中未找到 'OPENAI_API_KEY' 键。")
        return file_key
    except Exception as e:
        print(f"❌ 读取 {CONFIG_FILENAME} 时发生错误: {e}")
        return None

# --- 主测试逻辑 ---
def test_openai_api():
    """执行密钥加载和 API 调用测试。"""
    api_key = load_api_key()
    
    if not api_key:
        print("\n🔑 无法加载 API 密钥。测试终止。")
        return

    try:
        # 使用加载的密钥初始化客户端
        client = OpenAI(api_key=api_key)
        
        print(f"\n🚀 正在使用模型 {LLM_MODEL} 执行结构化 API 测试...")
        
        # !!! 警告: 以下 client.responses.parse() 方法不是当前 OpenAI SDK (>= 1.0) 
        # 官方推荐获取结构化输出的方式，很可能导致 AttributeError 或行为异常。
        # 官方推荐的方法是 client.chat.completions.create(response_model=...).
        response = client.responses.parse(
            model=LLM_MODEL,
            input=[
                {
                    "role": "system",
                    "content": "You are a helpful math tutor. Guide the user through the solution step by step.",
                },
                {"role": "user", "content": "how can I solve 8x + 7 = -23"},
            ],
            text_format=MathReasoning,
        )

        # 验证结果 (使用用户指定的 .output_parsed)
        math_reasoning: MathReasoning = response.output_parsed
        
        print("\n---------------------------------------------------")
        print("✅ API 调用成功! 密钥有效，结构化输出已解析。")
        print("---------------------------------------------------")
        print("--- 步骤解析 ---")
        for i, step in enumerate(math_reasoning.steps):
            print(f"Step {i+1}: {step.explanation}")
            print(f"  Result: {step.output}")
        print(f"\n--- 最终答案 ---")
        print(f"Final Answer: {math_reasoning.final_answer}")
        print("---------------------------------------------------")

    except APIError as e:
        print("\n---------------------------------------------------")
        print(f"❌ API 调用失败。请检查密钥权限、额度和模型名称。")
        print(f"错误详情: {e}")
        print("---------------------------------------------------")
    except Exception as e:
        print(f"❌ 发生了意外错误: {e}")


if __name__ == "__main__":
    test_openai_api()