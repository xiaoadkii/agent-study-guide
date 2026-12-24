import os
from pathlib import Path

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_openai import ChatOpenAI
from langchain.chat_models import init_chat_model



def get_weather(city: str) -> str:
    """Get weather for a given city."""
    # 练习用的模拟工具，不会查询真实天气。
    return f"It's always sunny in {city}!"


def build_agent():
    load_dotenv(Path(__file__).with_name(".env"))
    required = ("LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL")
    missing = [key for key in required if not os.getenv(key, "").strip()]
    if missing:
        raise ValueError(f"请检查 .env 中的必填配置：{', '.join(missing)}")

    # 1. 在模型上配置 OpenAI 兼容接口。base_url 填到 /v1 即可。
    model = ChatOpenAI(
        model=os.environ["LLM_MODEL"],
        base_url=os.environ["LLM_BASE_URL"],
        api_key=os.environ["LLM_API_KEY"],
    )

    # 2. 把模型实例交给 LangChain，由 Agent 负责调用工具并把结果传回模型。
    return create_agent(
        model=model,
        tools=[get_weather],
        system_prompt="You are a helpful assistant. Use get_weather for weather questions.",
    )


if __name__ == "__main__":
    # 3. invoke 才开始执行对话。最后一条消息是模型的最终回答。
    agent = build_agent()
    result = agent.invoke(
        {"messages": [{"role": "user", "content": "What's the weather in Beijing?"}]}
    )
    print(result)
    print("===========")
    for message in result["messages"]:
        for call in getattr(message, "tool_calls", []):
            print(call["name"], call["args"])
    print(result["messages"][-1].text)
