import os
from pathlib import Path

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_openai import ChatOpenAI


def get_weather(city: str) -> str:
    """Get weather for a given city."""
    return f"It's always sunny in {city}!"


def require_env(name: str) -> str:
    """读取必填配置，缺失时提示变量名。"""
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"缺少配置 {name}，请在项目根目录的 .env 中填写。")
    return value


def main() -> None:
    # 从 agent.py 同级目录加载 .env；进程中已有的环境变量优先。
    load_dotenv(Path(__file__).with_name(".env"))

    # 用自定义地址调用提供商的 OpenAI 兼容 Chat Completions 接口。
    model = ChatOpenAI(
        model=require_env("LLM_MODEL"),
        base_url=require_env("LLM_BASE_URL"),
        api_key=require_env("LLM_API_KEY"),
        use_responses_api=False,
    )
    agent = create_agent(
        model=model,
        tools=[get_weather],
        system_prompt="You are a helpful assistant",
    )

    result = agent.invoke(
        {"messages": [{"role": "user", "content": "What's the weather in San Francisco?"}]}
    )
    print(result["messages"][-1].content_blocks)


if __name__ == "__main__":
    main()
