# LangChain 快速学习文档｜从模型调用到工具 Agent

沿用本项目的天气示例。先用 `ChatOpenAI` 发一次模型请求，再用 `create_agent` 让模型选择工具和传入参数。最后练习结构化输出、会话记忆和 FastAPI 流式接入。

| 学习目标 | 对应章节 |
| --- | --- |
| 跑通模型，理解输入输出 | [1 · 环境与模型](#setup) → [2 · 消息与提示词](#messages) |
| 理解城市参数如何传进函数 | [3 · 工具调用](#tools) → [4 · 离线验证](#offline) |
| 让调用方拿到确定的数据结构 | [5 · 结构化输出](#structured) |
| 接入已有对话服务 | [6 · 流式输出](#stream) → [7 · 会话与持久化](#memory) |
| 把示例推进到项目里 | [8 · 调试、限制与后续练习](#next) |

本文对照 [LangChain Python 官方文档](https://docs.langchain.com/oss/python/langchain/overview) 和 [Python API 参考](https://reference.langchain.com/python/)，示例以项目实际安装的 `langchain 1.7.0`、`langchain-openai 1.8.11`、`langgraph 1.3.5` 为基线。命令均在项目根目录执行。

<a id="setup"></a>

## 1. 环境与第一次模型调用

已有依赖时运行 `uv sync --locked`。本项目把接口地址、密钥、模型 ID 放在根目录的 `.env`。地址使用供应商文档给出的 API 基础地址，例如硅基流动当前配置为 `https://api.siliconflow.cn/v1`。`ChatOpenAI` 会拼接请求路径，别在基础地址后再加 `/chat/completions`。

```dotenv
LLM_BASE_URL=https://api.siliconflow.cn/v1
LLM_API_KEY=your-api-key
LLM_MODEL=供应商提供的完整模型ID
```

`load_dotenv()` 默认保留当前进程里已有的环境变量，因此终端里预先设置的同名变量可能优先于 `.env`。密钥留在本地环境中。

把下面代码保存为根目录的 `model_lab.py`。后面的模型实验会复用 `build_model`。

```python
import os
from pathlib import Path

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI


def build_model() -> ChatOpenAI:
    load_dotenv(Path(__file__).with_name(".env"))
    return ChatOpenAI(
        model=os.environ["LLM_MODEL"],
        base_url=os.environ["LLM_BASE_URL"],
        api_key=os.environ["LLM_API_KEY"],
        timeout=30,
        max_retries=1,
    )


if __name__ == "__main__":
    response = build_model().invoke("用一句话解释 HTTP。")
    print(response.text)
```

```powershell
uv run python .\model_lab.py
```

`ChatOpenAI` 封装模型请求，`invoke` 返回 `AIMessage`。兼容 OpenAI 接口的供应商可以使用自定义 `base_url`，工具调用和原生结构化输出等能力还要看实际模型与供应商。一次调用的 `timeout` 和重试配置也不等于整个 Agent 的总时限，因为 Agent 可能调用模型多次。[模型与供应商](https://docs.langchain.com/oss/python/concepts/providers-and-models#openai-compatible-endpoints)

<a id="messages"></a>

## 2. 消息、提示词与模型返回值

| 类型 | 含义 | 例子 |
| --- | --- | --- |
| `SystemMessage` | 给模型设定任务和行为 | 用中文回复，最多两句话 |
| `HumanMessage` | 用户输入 | 北京的天气怎么样？ |
| `AIMessage` | 模型回复，可能包含工具调用 | `tool_calls` 中请求 `get_weather` |
| `ToolMessage` | 工具执行结果 | 通过 `tool_call_id` 对应原来的请求 |

字典消息使用 `user`、`assistant`、`system` 等角色。导入消息类适合构造消息或检查类型。`AIMessage.text` 提取可读文本，`content_blocks` 用于查看结构化内容块，`tool_calls` 表示模型提出的工具调用。[消息](https://docs.langchain.com/oss/python/langchain/messages)

### 用模板复用提示词

把下面代码保存为 `prompt_lab.py`。`prompt | model | parser` 会依次格式化提示词、请求模型、提取字符串。需要查看工具调用或用量时，从模型保留 `AIMessage`，省略文本解析这一步。

```python
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate

from model_lab import build_model

prompt = ChatPromptTemplate.from_messages([
    ("system", "你是 Python 助教。用中文回答，最多两句话。"),
    ("human", "请解释 {topic}。"),
])
chain = prompt | build_model() | StrOutputParser()
print(chain.invoke({"topic": "异步迭代器"}))
```

对 Chat Model，用 `invoke` 获取完整消息，`ainvoke` 用于异步等待结果，`stream` 和 `astream` 用于逐段消费。Agent 也提供这些方法，但输入通常是 `{"messages": [...]}`，返回值是包含消息的状态字典。一次翻译、摘要或分类通常直接调用模型即可。需要模型看工具结果后继续决定下一步时，再使用 `create_agent`。[Chat Models](https://docs.langchain.com/oss/python/langchain/models)

<a id="tools"></a>

## 3. 用 create_agent 跑通天气工具

打开根目录的 [agent.py](../agent.py)，运行 `uv run python .\agent.py`。这个文件里有三层配置。

| 负责什么 | 本项目的写法 |
| --- | --- |
| 连接哪个模型服务 | `ChatOpenAI(model=..., base_url=..., api_key=...)` |
| 给模型哪些工具，按什么任务说明行动 | `create_agent(model=model, tools=[get_weather], system_prompt=...)` |
| 本次请求问什么 | `agent.invoke({"messages": [...]})` |

对于常规供应商，也可以传 `model="供应商:模型名"`，由 LangChain 初始化相应的模型集成。自定义 API 地址和已有 `LLM_*` 环境变量时，传入模型实例会明确配置来源。[create_agent API](https://reference.langchain.com/python/langchain/agents/factory/create_agent)

### Beijing 是怎么传进 city 的？

```text
HumanMessage    What's the weather in Beijing?
AIMessage       tool_calls = [{name: get_weather, args: {city: Beijing}, ...}]
ToolMessage     工具运行后返回 It's always sunny in Beijing!
AIMessage       模型根据工具结果回答
```

`def get_weather(city: str) -> str` 的函数名、类型标注和文档字符串帮助 LangChain 生成工具描述。模型读到描述后生成参数，Agent 执行 Python 函数，并把结果带回给模型。天气示例返回固定的模拟天气，城市由函数实参决定。

先看中间消息，再看最终回复。如果 `tool_calls` 里的 `city` 已经错了，检查实际传入的问题、会话历史和工具说明。若参数和工具输出都对，问题出在最终生成。只配置工具时，模型可能选择直接回答，诊断时先确认有没有 `tool_calls`。[Tools](https://docs.langchain.com/oss/python/langchain/tools)

<a id="offline"></a>

## 4. 离线验证整条工具调用链

将以下代码保存为 `offline_agent_lab.py`。模拟模型第一轮返回工具调用，第二轮返回最终文本。真实执行的是 LangChain Agent 和项目里的 Python 工具。这个例子可以验证消息与工具如何交接，用真实模型时再观察它会不会选对工具和参数。

```python
from langchain.agents import create_agent
from langchain.messages import AIMessage, ToolMessage
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel

from agent import get_weather


class ScriptedToolModel(FakeMessagesListChatModel):
    def bind_tools(self, tools, **kwargs):
        # 测试模型按预设消息发出工具调用。
        return self


model = ScriptedToolModel(responses=[
    AIMessage(content="", tool_calls=[
        {"name": "get_weather", "args": {"city": "Beijing"}, "id": "weather-1"}
    ]),
    AIMessage(content="模拟天气：Beijing 晴。"),
])
agent = create_agent(model=model, tools=[get_weather])
result = agent.invoke({
    "messages": [{"role": "user", "content": "What's the weather in Beijing?"}],
})

human, request, observation, answer = result["messages"]
assert request.tool_calls[0]["args"] == {"city": "Beijing"}
assert isinstance(observation, ToolMessage)
assert observation.tool_call_id == request.tool_calls[0]["id"]
assert observation.content == "It's always sunny in Beijing!"
print(answer.text)
```

```powershell
uv run python .\offline_agent_lab.py
```

预期看到 `模拟天气：Beijing 晴。`。在真实 Agent 调试中，`result["messages"][-1].text` 适合读取已正常完成的文本回复。最后一条是工具结果、执行被中断或达到调用上限时，要根据返回状态决定如何响应。[Agents](https://docs.langchain.com/oss/python/langchain/agents)

<a id="structured"></a>

## 5. 用 Pydantic 获取结构化输出

只需要从文本抽取字段时，可以直接在模型上用 `with_structured_output(Schema)`。对 ChatOpenAI 的兼容端点，若模型支持工具调用，可以用 `method="function_calling"`，并验证供应商对该功能的支持。如果需要 Agent 先查工具再按固定格式回答，可用 `create_agent(response_format=ToolStrategy(Schema))`，最后取 `structured_response`。

下面保存为 `structured_lab.py`。模型把一句话里的城市提取为 `WeatherRequest`。示例用 Agent 的工具策略展示 `structured_response`，这次没有外部天气工具。

```python
from langchain.agents import create_agent
from langchain.agents.structured_output import ToolStrategy
from pydantic import BaseModel, Field

from model_lab import build_model


class WeatherRequest(BaseModel):
    city: str = Field(min_length=1, description="用户问天气的城市")


agent = create_agent(
    model=build_model(),
    tools=[],
    system_prompt="从用户消息中提取城市，保留用户使用的地名。",
    response_format=ToolStrategy(WeatherRequest),
)

result = agent.invoke({
    "messages": [{"role": "user", "content": "请告诉我北京的天气。"}],
})
request = result["structured_response"]
print(request.city)
print(request.model_dump())
```

如果直接传入 `response_format=WeatherRequest`，LangChain 会根据模型能力选择策略。`ProviderStrategy` 使用供应商原生结构化输出，`ToolStrategy` 使用工具调用。兼容端点的能力要实测。类型校验能约束字段形状，城市是否符合业务规则仍由应用处理。[结构化输出](https://docs.langchain.com/oss/python/langchain/structured-output)

<a id="stream"></a>

## 6. 学会读 Agent 的流式事件

直接模型的 `astream` 产出消息片段。Agent 的 `astream` 还能产出工具执行等过程。用 `version="v2"` 可以读取统一的 `type`、`ns` 和 `data`。在当前依赖版本中，省略 `version` 会使用旧版返回形状。

| `stream_mode` | 何时使用 | `data` 的形状 |
| --- | --- | --- |
| `"messages"` | 展示模型输出片段 | `(message_chunk, metadata)` |
| `"updates"` | 查看每个步骤完成后的状态变更 | `{节点名: 状态更新}` |
| `"custom"` | 从工具主动发出业务进度 | 自己定义的数据 |

下面保存为 `stream_lab.py`。同时查看文本和步骤名字，不打印原始工具结果或模型推理内容。

```python
import asyncio

from agent import build_agent


async def main() -> None:
    agent = build_agent()
    payload = {"messages": [{"role": "user", "content": "北京的天气怎么样？"}]}
    async for part in agent.astream(
        payload, stream_mode=["messages", "updates"], version="v2"
    ):
        if part["type"] == "messages":
            chunk, metadata = part["data"]
            if metadata.get("langgraph_node") == "model" and chunk.text:
                print(chunk.text, end="", flush=True)
        elif part["type"] == "updates":
            print("\n步骤完成", ", ".join(part["data"]))
    print()


if __name__ == "__main__":
    asyncio.run(main())
```

模型可能在调用工具前也输出文本，`messages` 会包含这部分。如果产品需要只发送最终回复，要明确标记最终生成节点，或在 Agent 完成后再取最终文本。看完整工具调用和参数时，读 `updates` 里的已完成消息比逐个拼接工具参数片段更方便。[流式输出](https://docs.langchain.com/oss/python/langchain/streaming)

### 对接现有 FastAPI 接口时怎么分工？

| 现有模块 | 接入后负责什么 |
| --- | --- |
| `app/deps.py` | 验证身份和对话归属 |
| `app/services/agent.py` | 调用 `ainvoke` 或 `astream`，提取适合对外发送的数据 |
| `app/routers/sessions.py` | 普通接口返回 `ChatOut`，流式接口发送 SSE `delta`、`done` 或约定的 `error` 事件 |

当前服务端的 `generate` 是回显示例。接模型时可以保留路由结构，把 `astream` 收到的文本片段转给 SSE。流开始前做身份与参数检查，流中发生异常时按协议发错误事件。一次纯文本请求可以直接用 `ainvoke`，避免为取得完整答复逐段组装。[FastAPI 指南](fastapi-quickstart.md)

<a id="memory"></a>

## 7. 用 Checkpointer 保存会话状态

### Checkpointer 保存什么？

`create_agent()` 在 LangGraph 上运行。Checkpointer 保存 Agent 的执行状态，例如用户消息、模型发出的工具请求、工具结果，以及后面还有哪些节点待运行。会话记忆和中断恢复都用到这些信息。

```text
收到问题 → 模型请求工具 → 工具返回结果 → 模型生成最终回复
```

LangGraph 在每个 **super-step** 的边界生成状态快照。串行流程可以先理解成每完成一个节点就到达一个边界。能够并行运行的一组节点可以同处一个 super-step。所以一次 `invoke()` 可以留下多个快照。[LangGraph Checkpointers](https://docs.langchain.com/oss/python/langgraph/checkpointers)

### 用同一个 thread_id 延续对话

保存为 `memory_lab.py`。同一个 `thread_id` 的第二次调用只提交新的用户消息，checkpointer 会接续之前的图状态。换一个 ID 就开启独立的会话。

```python
from langchain.agents import create_agent
from langgraph.checkpoint.memory import InMemorySaver

from model_lab import build_model

agent = create_agent(model=build_model(), checkpointer=InMemorySaver())
config = {"configurable": {"thread_id": "alice:weather-1"}}

agent.invoke(
    {"messages": [{"role": "user", "content": "我叫小林，记住我的名字。"}]},
    config=config,
)
result = agent.invoke(
    {"messages": [{"role": "user", "content": "我叫什么名字？"}]},
    config=config,
)
print(result["messages"][-1].text)
```

`InMemorySaver` 适合单进程练习。在同一个 Agent 上用同一个 `thread_id` 调用第二次时，只传这轮新增的消息。Checkpointer 会恢复之前的状态。再次提交整段历史可能导致消息重复。FastAPI 可以在应用启动时创建 Agent 和 Saver，每个请求复用它们。每次重新创建内存 Saver 会从空状态开始。[LangChain 短期记忆](https://docs.langchain.com/oss/python/langchain/short-term-memory)

### 看 Agent 已经存下哪些状态

把这段追加到 `memory_lab.py` 末尾。

```python
snapshot = agent.get_state(config)
for message in snapshot.values["messages"]:
    print(message.type, message.text)

print("下一步节点", snapshot.next)

for item in agent.get_state_history(config, limit=5):
    print(
        "步骤", item.metadata.get("step"),
        "消息数", len(item.values.get("messages", [])),
        "下一步", item.next,
    )
```

| 看哪个值 | 表示什么 |
| --- | --- |
| `thread_id` | 一段会话或长期任务的标识，一段会话有多个快照 |
| `snapshot.config["configurable"]["checkpoint_id"]` | 当前这个快照的标识。只给 `thread_id` 时，通常读取最新快照 |
| `snapshot.values` | 快照里的状态，例如 `messages` 和工具结果 |
| `snapshot.next` | 后面待运行的节点。本例已完成，所以是 `()` |
| `get_state_history()` | 按从新到旧的顺序遍历快照，适合查看某个步骤前后的变化 |

### 暂停、恢复与回放

下面是一个独立的审批练习，可以保存成 `checkpoint_review_lab.py` 并运行 `uv run python .\checkpoint_review_lab.py`。这个例子只执行本地图，无需模型 API。

```python
from typing import TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt


class ReviewState(TypedDict, total=False):
    draft: str
    approved: bool


def review(state: ReviewState):
    approved = interrupt({"draft": state["draft"]})
    return {"approved": approved}


graph = (
    StateGraph(ReviewState)
    .add_node("review", review)
    .add_edge(START, "review")
    .add_edge("review", END)
    .compile(checkpointer=InMemorySaver())
)
config = {"configurable": {"thread_id": "approval-001"}}

paused = graph.invoke({"draft": "请确认这份草稿。"}, config=config)
print(paused["__interrupt__"])

result = graph.invoke(Command(resume=True), config=config)
print(result["approved"])  # True
```

第一次运行在 `interrupt()` 处暂停。恢复时用同一个 `thread_id`，通过 `Command(resume=True)` 把审批结果交给工作流。恢复会重新进入暂停节点的开头，因此发邮件、写入订单等实际操作应放到确认之后，并通过操作 ID 防止重试时重复执行。[LangGraph Interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts)

排查历史问题时，可以从 `get_state_history(config)` 找到有待执行节点的旧快照，再用 `graph.invoke(None, config=old_snapshot.config)` 回放。也可以用 `update_state()` 从旧快照派生一个分支，试不同的状态。旧快照之后的步骤可能再次调用模型或工具。遇到审批节点时会再次暂停。[LangGraph Time Travel](https://docs.langchain.com/oss/python/langgraph/use-time-travel)

### Saver 怎么选，和 SQLAlchemy 怎么配合？

| 要保存的数据 | 适合放在哪里 |
| --- | --- |
| 同一会话的执行状态、工具结果和暂停位置 | Checkpointer。`InMemorySaver` 适合练习，重启后会丢失。SQLite 可用于本地持久化，多个服务实例可以用共享的 PostgreSQL |
| 会话归属、聊天列表、前端历史消息 | 项目的 SQLAlchemy 业务表 |
| 用户跨会话的偏好 | LangGraph Store 或业务数据库，按已验证的用户身份查找 |

持久化后端还可以配合 `durability` 控制写入时机。`"sync"` 等当前状态写完再走下一步，`"async"` 可以边执行下一步边写入，`"exit"` 在工作流退出时写入。内存 Saver 即使用 `"sync"`，也只会同步写到当前进程的内存。[LangGraph Checkpointers](https://docs.langchain.com/oss/python/langgraph/checkpointers)

接到本项目时，先用 SQLAlchemy 查清当前用户是否有权限访问会话，再用已经校验归属的会话 ID 生成稳定的 `thread_id`。Agent 每轮接收本次输入，前端聊天列表从业务表读取。需要跨会话共享偏好时，明确从 Store 或业务表读取哪些字段。[SQLAlchemy 快速学习文档](SQLAlchemy快速学习文档.md)

<a id="next"></a>

## 8. 调试、限制调用和练习

| 现象 | 先看哪里 |
| --- | --- |
| 缺少 `LLM_API_KEY` 等配置 | 检查 `.env` 路径、命名和终端里已有的同名变量 |
| HTTP 401、403 或 404 | 检查密钥权限、基础 URL、模型 ID，以及供应商是否开通该模型 |
| 模型回答了天气，却没运行工具 | 看 `AIMessage.tool_calls`，再查模型是否支持工具调用、工具描述是否清楚 |
| 城市错了 | 比较用户输入、`tool_calls[0]["args"]`、`ToolMessage.content` 和最终文本 |
| 异步接口长时间等待 | 区分供应商超时、工具超时、模型调用次数以及整次请求的时限 |
| 结构化输出失败 | 检查选用的策略和模型能力，再看工具参数、校验错误和重试 |
| 不同会话看到同一段历史 | 检查 `thread_id` 是否生成正确，是否在使用前校验会话归属 |

### 在执行层限制工具和模型

可以在 `create_agent(...)` 增加 `middleware=[ModelCallLimitMiddleware(run_limit=4)]`，从 `langchain.agents.middleware` 导入。这个限制只覆盖一次执行中的模型调用次数。要约束总耗时，可以在服务层为 `await agent.ainvoke(...)` 加总时限，并为工具设置自己的网络超时。

工具函数执行前要做参数校验和权限检查。例如查笔记时用服务端确认过的用户限定查询范围。涉及发送消息、写数据等操作时，明确失败处理、确认机制和幂等规则。[中间件](https://docs.langchain.com/oss/python/langchain/middleware/built-in)

### 用三个实验串起项目

1. **工具参数**　先跑离线示例，再跑 `agent.py`。把城市换成 Shanghai，逐条查看问题、模型生成的参数、工具结果和最终文本。
2. **会话隔离**　跑记忆示例，把第二次调用改成另一个 `thread_id`。用 `agent.get_state(config).values["messages"]` 检查两条会话分别保存了哪些消息。
3. **HTTP 接入**　先用 `ainvoke` 接普通对话，再用 `astream` 接 SSE。为每个已验证的会话分配稳定的 `thread_id`，用测试客户端验证正常返回、越权访问和流结束事件。

需要显式定义步骤、分支或审批暂停时，继续学 [LangGraph](https://docs.langchain.com/oss/python/langgraph/overview)。复杂任务需要计划、文件访问和子 Agent 时，再看 [Deep Agents](https://docs.langchain.com/oss/python/deepagents/overview)。当你要追查一次模型及工具调用的耗时，或比较提示词变更前后的表现，可以接入 [LangSmith](https://docs.langchain.com/langsmith/home) 的追踪和评估。
