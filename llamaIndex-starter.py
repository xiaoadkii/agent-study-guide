import asyncio
import os
from pathlib import Path

from dotenv import load_dotenv
from llama_index.core.agent.workflow import FunctionAgent
from llama_index.llms.openai_like import OpenAILike


def multiply(a: float, b: float) -> float:
    """Useful for multiplying two numbers."""
    return a * b


def build_agent() -> FunctionAgent:
    # 读取与脚本同目录的 .env，并保留终端里已有的环境变量。
    load_dotenv(Path(__file__).with_name(".env"))
    required = ("LLM_MODEL", "LLM_BASE_URL", "LLM_API_KEY")
    missing = [key for key in required if not os.getenv(key, "").strip()]
    if missing:
        raise ValueError(f"请检查 .env 中的必填配置：{', '.join(missing)}")

    # OpenAI 兼容接口的基础地址在 LlamaIndex 中叫 api_base。
    llm = OpenAILike(
        model=os.environ["LLM_MODEL"],
        api_base=os.environ["LLM_BASE_URL"],
        api_key=os.environ["LLM_API_KEY"],
        is_chat_model=True,
        is_function_calling_model=True,
    )
    return FunctionAgent(
        tools=[multiply],
        llm=llm,
        system_prompt="You are a helpful assistant. Use the multiply tool for multiplication.",
        streaming=False,
    )


async def main() -> None:
    agent = build_agent()
    response = await agent.run(user_msg="What is 1234 * 4567?")
    print(str(response))


if __name__ == "__main__":
    asyncio.run(main())
