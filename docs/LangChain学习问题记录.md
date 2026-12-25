# LangChain 学习问题记录

## 01｜怎么知道该用哪个 `BaseChatModel` 子类？

**先查调用地址提供的 API，再选 LangChain 适配类。** 用 Java 的思路理解，可以把 `BaseChatModel` 看作统一的抽象基类。`ChatOpenAI`、`ChatAnthropic` 等子类负责处理各自的请求格式、认证方式及响应解析，上层代码可以通过 `model.invoke(...)` 调用模型，或者把模型实例交给 `create_agent(model=model, ...)`。

### 常见接口和适配类

| 实际调用的接口 | LangChain 类 | Python 依赖包 |
| --- | --- | --- |
| OpenAI API，或 OpenAI 兼容的 Chat Completions 接口 | `ChatOpenAI` | `langchain-openai` |
| Anthropic 原生 API | `ChatAnthropic` | `langchain-anthropic` |
| Google Gemini 原生 API | `ChatGoogleGenerativeAI` | `langchain-google-genai` |
| Ollama 原生 API | `ChatOllama` | `langchain-ollama` |

同一个 Qwen 模型，通过 Ollama 原生接口可以用 `ChatOllama`，通过 OpenAI 兼容网关则可以用 `ChatOpenAI`。接入新服务时，优先找服务商的 Python 示例。看到 `from openai import OpenAI`、自定义 `base_url` 和 `client.chat.completions.create(...)`，就可以从 `ChatOpenAI` 开始接入。需要供应商特有的功能或响应字段时，再查看对应的专用集成。 [LangChain 模型与提供商](https://docs.langchain.com/oss/python/concepts/providers-and-models) · [聊天模型集成列表](https://docs.langchain.com/oss/python/integrations/chat/index)

### 对照项目中的 `agent.py`

| `.env` 变量 | 对应参数 | 用途 |
| --- | --- | --- |
| `LLM_BASE_URL` | `base_url` | 模型服务的 API 基地址 |
| `LLM_MODEL` | `model` | 服务商要求的模型 ID |
| `LLM_API_KEY` | `api_key` | 该服务的访问密钥 |

项目根目录的 `agent.py` 使用 `load_dotenv(Path(__file__).with_name(".env"))` 读取脚本同级的 `.env`。同名变量已存在于进程环境时，以进程环境为准。`use_responses_api=False` 让 `ChatOpenAI` 使用 Chat Completions 接口，所以 `LLM_BASE_URL` 要填服务商给的 API 基地址，例如 `https://api.example.com/v1`，客户端会拼接 `/chat/completions`。 [查看项目中的 agent.py](../agent.py) · [ChatOpenAI 参数参考](https://reference.langchain.com/python/langchain-openai/chat_models/base/ChatOpenAI)

教程里的 `create_agent(model="openai:模型ID", ...)` 是 LangChain 的快捷写法，`openai:` 用于选择适配器。本项目显式创建了 `ChatOpenAI`，所以 `LLM_MODEL` 填服务商给出的原始模型 ID。 [LangChain Agent 的模型配置](https://docs.langchain.com/oss/python/langchain/agents#model)

### 怎么确认选对了？

1. **先测普通对话。** 用 `model.invoke("你好")` 检查模型地址、密钥和模型 ID 能否正常配合。
2. **再测工具调用。** 本项目的 `create_agent` 注册了 `get_weather`。在项目根目录运行 `uv run agent.py`，检查 `result["messages"]` 里是否有 `get_weather` 的工具消息。最终回复即使回答了天气，也可能来自模型直接生成；工具消息才能确认它实际调用了函数。
3. **按需核对其他能力。** 如果项目还需要流式输出、图片输入或结构化输出，查证适配类、具体模型及网关是否都支持所需功能。 [LangChain 聊天模型功能对照](https://docs.langchain.com/oss/python/integrations/chat/index#featured-models)

## 02｜`create_agent` 和 `create_deep_agent` 的结果怎么读？

`research_agent.py` 给两种 Agent 传了同一个 `ChatOpenAI` 实例、同一个下载工具和同一个问题。Deep Agents 在基础 Agent 上提供了文件等内置工具，所以模型可以在下载失败后尝试查找已有文件。原脚本只打印每次调用的最后一条消息，完整的工具执行记录保存在 `result["messages"]`。 [查看 research_agent.py](../research_agent.py) · [Deep Agents 工具文档](https://docs.langchain.com/oss/python/deepagents/tools)

| 本次看到的输出 | 怎么理解 |
| --- | --- |
| `create_agent` 回复 `Let me retry`，同时打印了 `<｜DSML｜...>` | 标记出现在 `type: 'text'` 的块里。如果这一轮 `AIMessage.tool_calls` 为空，Agent 就没有结构化调用可执行。要确认之前有没有下载过，继续看历史中的 `ToolMessage`。 |
| `create_deep_agent` 给出失败报告和两个 `null` | 报告称下载遇到了证书链校验错误。两个 `null` 表示行数和行位置无法核实，简介来自模型已有知识。 |
| 报告称搜索 `/` 找不到本地副本 | 这个脚本使用默认的 `StateBackend`，`/` 是当前会话的虚拟文件系统根目录。把文件放到项目目录后，若希望 Agent 能读取它，需要提供相应的文件访问方式。 |

通常一次工具调用会留下这样的记录：`AIMessage.tool_calls` 提出调用 → Python 执行工具 → `ToolMessage` 记录结果 → 模型根据结果继续。 [LangChain 消息文档](https://docs.langchain.com/oss/python/langchain/messages#tool-message) · [Deep Agents 默认文件后端](https://docs.langchain.com/oss/python/deepagents/backends#statebackend)

### 排查步骤与 PowerShell 命令

下面的命令都从项目根目录运行。先看报错落在哪个环节，再选择对应的命令。

**1. 脚本还没开始就报导入错误或依赖错误。**

```powershell
uv --version
uv lock --check --offline
uv run --locked --offline python -c "from importlib.metadata import version; from deepagents import create_deep_agent; print('deepagents', version('deepagents')); print('langchain-openai', version('langchain-openai'))"
```

第一条看 uv 版本，第二条核对锁文件与 `pyproject.toml`，第三条用项目的 Python 验证导入和实际安装的版本。如果环境缺包，可以用 `uv sync --locked` 按锁文件同步。`uv add ...` 报的 PyPI TLS 错误发生在安装依赖阶段，目标地址通常是 `pypi.org`。

**2. 脚本提示缺少 `LLM_*` 配置。**

```powershell
uv run --locked --offline python -c "import os; from dotenv import load_dotenv; load_dotenv('.env'); print({k: bool(os.getenv(k, '').strip()) for k in ('LLM_API_KEY', 'LLM_BASE_URL', 'LLM_MODEL')})"
```

输出只显示三个变量是否有值。这里的 `True` 表示有配置，密钥是否有效还要看模型 API 的响应。

**3. 模型能回答，但下载工具返回 `Fetch failed`。**

先直接调用原脚本的 Python 工具，把模型和 Agent 排除出这次测试：

```powershell
@'
from research_agent import fetch_text_from_url

url = "https://www.gutenberg.org/files/64317/64317-0.txt"
result = fetch_text_from_url.invoke({"url": url})
print(result if result.startswith("Fetch failed:") else f"OK, {len(result)} characters")
'@ | uv run --locked --offline python -
```

如果看到同样的 `CERTIFICATE_VERIFY_FAILED`，问题出现在 Python 请求 Gutenberg 时。再用另一个客户端测试同一地址：

```powershell
curl.exe --head --location --max-time 15 "https://www.gutenberg.org/files/64317/64317-0.txt"
```

`curl.exe` 会跟随重定向并显示 HTTP 响应头。若 curl 成功而 Python 仍报证书错误，重点检查 Python 的证书信任配置和当前代理。命令中的 `--offline` 控制 uv 的依赖获取，脚本里的 `urlopen()` 仍会发出 HTTPS 请求。

**4. 模型说自己会调用工具，结果里却看不出有没有执行。**

把下面的调试代码临时放在 `research_agent.py` 两次 `invoke()` 后面，再运行 `uv run --locked research_agent.py`。这次运行会请求模型服务。

```python
for label, result in [
    ("create_agent", agent_result),
    ("create_deep_agent", deep_agent_result),
]:
    print(f"\n{label}")
    for message in result["messages"]:
        if message.type == "ai":
            print("AI 请求工具", [(call["name"], call["id"]) for call in message.tool_calls])
        elif message.type == "tool":
            print("工具返回", message.name, message.tool_call_id, str(message.content)[:160])
```

- 有工具名和调用 ID，说明模型发出了结构化请求。带相同 ID 的 `ToolMessage` 是对应的执行结果。
- 工具返回 `Fetch failed`，说明应该先排查下载。这个脚本会把 `URLError` 转成字符串返给模型，所以 Agent 可以继续生成报告。
- 最后一条 AI 消息的工具列表为空通常表示该轮已结束。如果它同时说“准备重试”，并把 DSML 标记放在正文，就检查模型接口有没有正确返回 `tool_calls`。

做对照实验时，可以先让两种 Agent 处理同一段固定短文本。先用 Python 按 `splitlines()` 算出预期行数和行号，再比较工具是否真的被调用、返回的数据是否一致。这样出现差异时，可以先聚焦在工具调用和结果处理上。

## 03｜打印 `AIMessage` 时没看到 `text`，为什么还能用 `.text`？

在 `agent.py` 的北京天气示例里，`result["messages"][-1]` 是一条 `AIMessage`。打印对象时能看到 `content`、`tool_calls` 等字段。`text` 是从 `BaseMessage` 继承的 `@property`，在访问 `message.text` 时根据 `content` 计算，因此不会作为独立字段出现在对象的打印结果或 `model_dump()` 里。

```python
last_message = result["messages"][-1]

print(last_message.content)  # The weather in Beijing is sunny! ☀️
print(last_message.text)     # The weather in Beijing is sunny! ☀️
```

- `content` 是字符串时，`.text` 直接取这段文本。北京天气示例属于这种情况。
- `content` 是列表时，`.text` 会依次拼接列表里的字符串和 `type="text"` 内容块，跳过图片、推理等其他类型的块。

向用户展示纯文本时用 `message.text`，不加括号。排查响应结构时看 `message.content`，排查模型是否请求调用工具时看 `message.tool_calls`。 [LangChain 消息文档](https://docs.langchain.com/oss/python/langchain/messages)

## 04｜模型用 `with_structured_output()`，Agent 怎么返回结构化结果？

`ChatOpenAI` 是聊天模型的适配器。它负责向模型服务发送消息、解析响应。由 `create_agent()` 创建的 Agent 还会维护消息状态、执行工具，并把工具结果交回模型。同样是调用 `batch()`，聊天模型的每一项可以是字符串，Agent 的每一项要和自己的 `invoke()` 一样传入带 `messages` 的字典。结构化输出也要在对应的层上配置。

| 需求 | 配置 | 读取结果 |
| --- | --- | --- |
| 直接让模型根据输入返回字段 | `model.with_structured_output(WeatherAnswer)` | 包装后的模型调用 `invoke()`，直接返回 `WeatherAnswer` |
| Agent 可以先调用工具，再按固定格式回答 | `create_agent(response_format=ToolStrategy(WeatherAnswer))` | 调用 `agent.invoke()` 后，从 `result["structured_response"]` 取 `WeatherAnswer` |

### 把北京天气回复变成字段

把下面的导入和模型定义放在根目录 `agent.py` 的 `build_agent()` 前面，再把 `build_agent()` 里原来的 `create_agent(...)` 调用替换为示例中的配置。保留函数里读取 `.env` 和创建 `ChatOpenAI` 的部分。

```python
from langchain.agents.structured_output import ToolStrategy
from pydantic import BaseModel, Field


class WeatherAnswer(BaseModel):
    city: str = Field(description="用户询问的城市")
    condition: str = Field(description="根据天气工具结果得到的天气状况")
```

```python
# build_agent() 内，在 model 已初始化之后
return create_agent(
    model=model,
    tools=[get_weather],
    system_prompt="回答天气问题时先调用 get_weather，再根据工具结果填写答案。",
    response_format=ToolStrategy(WeatherAnswer),
)
```

调用时照常传入消息，读取 Pydantic 对象。

```python
agent = build_agent()
result = agent.invoke({
    "messages": [{"role": "user", "content": "北京的天气怎么样？"}],
})
answer = result["structured_response"]
print(answer.city)
print(answer.condition)
print(answer.model_dump())
```

一次可能的输出是 `{'city': '北京', 'condition': '晴'}`。这里的天气来自现有的模拟工具。想确认 Agent 确实调用了 `get_weather`，看 `result["messages"]` 中是否有对应的 `ToolMessage`。Pydantic 校验字段是否符合声明，工具是否执行和天气是否真实要分别检查。

`ToolStrategy` 把输出结构提供给支持工具调用的模型，再校验模型返回的字段。也可以直接写 `response_format=WeatherAnswer`，由 LangChain 根据模型能力选择原生结构化输出或工具策略。兼容接口的能力取决于供应商与具体模型。 [LangChain 快速学习文档第 5 节](LangChain快速学习文档.md#structured) · [官方结构化输出文档](https://docs.langchain.com/oss/python/langchain/structured-output)
