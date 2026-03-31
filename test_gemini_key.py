import json
from pathlib import Path
from google import genai

def test_api_connection():
    # 1. 自动获取根目录 (脚本所在目录)
    ROOT_PATH = Path(__file__).parent.absolute()
    config_path = ROOT_PATH / "config.json"
    
    print(f"--- 正在验证 Gemini API Key ---")
    
    # 2. 加载 config.json
    if not config_path.exists():
        print(f"❌ 错误: 在 {ROOT_PATH} 找不到 config.json")
        return

    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            config = json.load(f)
            api_key = config.get("GEMINI_API_KEY")
    except Exception as e:
        print(f"❌ 错误: 读取配置文件失败: {e}")
        return

    if not api_key:
        print("❌ 错误: config.json 中没有找到 'GEMINI_API_KEY'")
        return

    # 3. 初始化 Client 并发送简单请求
    try:
        # 使用最便宜、速度最快的模型进行测试
        client = genai.Client(api_key=api_key)
        model_id = "gemini-2.0-flash" 
        
        print(f"正在连接 Gemini (模型: {model_id})...")
        
        response = client.models.generate_content(
            model=model_id,
            contents="Say 'API Key is working!' in a witty way."
        )
        
        # 4. 输出结果
        print("-" * 30)
        print(f"✅ 验证成功！")
        print(f"Gemini 回复: {response.text.strip()}")
        print("-" * 30)

    except Exception as e:
        print(f"❌ API 调用失败!")
        print(f"错误详情: {e}")

if __name__ == "__main__":
    test_api_connection()