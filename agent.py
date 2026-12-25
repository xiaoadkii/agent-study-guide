import os
from pathlib import Path

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_openai import ChatOpenAI
from langchain.chat_models import init_chat_model
from langchain.messages import AIMessage, ToolMessage, HumanMessage, SystemMessage
from functools import cache




def get_weather(city: str) -> str:
    """Get weather for a given city."""
    # 练习用的模拟工具，不会查询真实天气。
    return f"It's always sunny in {city}!"

@cache
def get_model() -> ChatOpenAI:
    load_dotenv(Path(__file__).with_name(".env"))
    # 1. 在模型上配置 OpenAI 兼容接口。base_url 填到 /v1 即可。
    return ChatOpenAI(
        model=os.environ["LLM_MODEL"],
        base_url=os.environ["LLM_BASE_URL"],
        api_key=os.environ["LLM_API_KEY"],
    )



def build_agent():
    # 2. 把模型实例交给 LangChain，由 Agent 负责调用工具并把结果传回模型。
    return create_agent(
        model=get_model(),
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
    print("===========")

    # 第三种调用方式,batch: 批量处理
    questions = [
        "Why do parrots have colorful feathers?",
        "How do airplanes fly?",
        "What is quantum computing?",
    ]
    # batch 的每项都要和 invoke 的单次输入一样，包含 messages。
    inputs = [
        {"messages": [{"role": "user", "content": question}]}
        for question in questions
    ]
    # responses = agent.batch(inputs, config={"max_concurrency": 2})

    # print("=== Batch results ===")
    # for question, response in zip(questions, responses, strict=True):
        # print(f"Q: {question}")
        # print(f"A: {response['messages'][-1].text}")

    # After a model makes a tool call
    # (Here, we demonstrate manually creating the messages for brevity)
    ai_message = AIMessage(
        content=[],
        tool_calls=[{
            "name": "get_weather",
            "args": {"city": "San Francisco"},
            "id": "call_123"
        }]
    )

    # Execute tool and create result message
    weather_result = "Sunny, 72°F"
    tool_message = ToolMessage(
        content=weather_result,
        tool_call_id="call_123"  # Must match the call ID
    )

    # Continue conversation
    messages = [
        HumanMessage("What's the weather in San Francisco?"),
        ai_message,  # Model's tool call
        tool_message,  # Tool execution result
    ]
    model_with_tools = get_model().bind_tools([get_weather])
    response = model_with_tools.invoke(messages)  # Model processes the result