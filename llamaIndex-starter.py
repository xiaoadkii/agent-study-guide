import asyncio
import os
from pathlib import Path

from dotenv import load_dotenv
from llama_index.core.agent.workflow import FunctionAgent, ToolCall, ToolCallResult
from llama_index.core.memory import Memory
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
    # 同一段对话的两次运行共用 Memory，保留前一轮的消息。
    memory = Memory.from_defaults(session_id="logan-demo")
    first_response = await agent.run(user_msg="My name is Logan", memory=memory)
    print(f"[第一轮回答] {first_response}")
    second_response = await agent.run(user_msg="What is my name?", memory=memory)
    print(f"[第二轮回答] {second_response}")
    print("===================")
    # run() 先返回处理器。通过它读取执行过程，再等待最终回答。
    handler = agent.run(user_msg="What is 1234 * 4567?")
    async for event in handler.stream_events():
        print(event)
        if isinstance(event, ToolCall):
            print(f"[工具调用] {event.tool_name}，参数 {event.tool_kwargs}", flush=True)
        elif isinstance(event, ToolCallResult):
            status = "工具错误" if event.tool_output.is_error else "工具结果"
            print(f"[{status}] {event.tool_name} → {event.tool_output}", flush=True)

    response = await handler
    print(f"[最终回答] {response}")


if __name__ == "__main__":
    asyncio.run(main())
