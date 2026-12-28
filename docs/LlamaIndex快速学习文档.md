# LlamaIndex 快速学习文档｜从工具调用到文档问答

跟着本项目做两个实验。先运行 `llamaIndex-starter.py`，观察模型如何调用乘法工具。再用两篇本地笔记跑通检索，亲手区分「找到了哪些资料」和「模型根据资料回答了什么」。

| 想做什么 | 从这里开始 |
| --- | --- |
| 用现有 `.env` 跑通工具调用 | [1 · 第一个 FunctionAgent](#agent) · [多轮对话](#chat-history) |
| 读懂文档、切分、向量和索引 | [2 · RAG 的数据流](#rag) |
| 不用密钥，先验证检索结果 | [3 · 离线检索实验](#offline) |
| 接真实嵌入模型、查询和持久化 | [4 · 文档问答](#query) |
| 判断该用哪个框架 | [5 · LlamaIndex、LangChain 和 LangGraph](#choose) |
| 检查常见故障 | [6 · 排错与练习](#troubleshoot) |

本文按项目当前版本编写，Python 3.12、LlamaIndex 0.14.26、`llama-index-llms-openai-like 0.9.0`。命令在项目根目录的 PowerShell 执行。

<a id="agent"></a>

## 1. 先跑通第一个 FunctionAgent

```powershell
uv sync --locked
uv run python .\llamaIndex-starter.py
```

[项目中的乘法示例](../llamaIndex-starter.py) 会读取脚本同目录的 `.env`，复用已有的 `LLM_MODEL`、`LLM_BASE_URL` 和 `LLM_API_KEY`。代码中有三个角色。

| 角色 | 本项目的对象 | 负责什么 |
| --- | --- | --- |
| 模型适配器 | `OpenAILike` | 把消息和工具定义发给 OpenAI 兼容端点 |
| 运行流程 | `FunctionAgent` | 读模型返回的工具名和参数，运行 Python 函数，把结果交回模型 |
| 工具 | `multiply(a: float, b: float)` | 完成确定性的计算，返回乘积 |

两个框架可以连同一个模型服务。LangChain 的 `ChatOpenAI` 用 `base_url`，LlamaIndex 的 `OpenAILike` 用 `api_base`。两处都填写服务商的 API 基础地址，例如 `https://api.siliconflow.cn/v1`。`is_chat_model=True` 声明按聊天接口使用，`is_function_calling_model=True` 声明模型支持工具调用。第二项要与实际能力匹配，检查时同时核对**模型、服务端接口和客户端适配器**。

### 看一眼真实的工具结果

传用户消息时使用关键字 `user_msg=`。本项目版本的弃用提示针对旧的位置参数签名，`run()` 仍然会返回可以等待的 `WorkflowHandler`。

在练习时，可以把脚本中 `main()` 里运行 Agent 的两行换成下面的代码。保留原来的 `agent = build_agent()`。

```python
from llama_index.core.agent.workflow import ToolCallResult

handler = agent.run(user_msg="What is 1234 * 4567?")
async for event in handler.stream_events():
    if isinstance(event, ToolCallResult):
        print(event.tool_name, event.tool_kwargs, str(event.tool_output))

response = await handler
print(str(response))
```

如果模型确实选择了工具，你会看到 `multiply`、参数和工具结果，最终回答应包含 `5,635,678`。即使最后的数字正确，也应以执行事件来确认有没有调用工具。这里读取的是工作流事件，在示例保持 `streaming=False` 的情况下也可以看到工具执行。

普通聊天只需 `llm.complete()` 或聊天接口。使用工具前，如果供应商没有原生 Tool Calling，可以评估 LlamaIndex 的 `ReActAgent`。它用模型生成的文本动作来组织工具调用，效果取决于模型是否能稳定遵守格式。业务上必须执行的运算或权限检查，可以直接用代码完成。

<a id="chat-history"></a>

### 让两轮对话记住 Logan

`Context` 保存工作流的运行状态。`Memory` 保存聊天消息。这两个对象在多轮对话里可以一起使用。

官网的入门示例创建一次 `ctx = Context(agent)`，然后两次都传 `ctx=ctx`。用项目里的 **LlamaIndex 0.14.26 和 Workflows 2.26.1** 实测，第二次使用已结束的 `Context` 时，Workflows 会先把上一轮状态序列化，再用快照启动新的运行。序列化跳过了默认的 `memory`，于是第二轮给模型的消息只有 `What is my name?`。把问题改用 `user_msg=` 传入仍会复现。[官网 Adding Chat History](https://developers.llamaindex.ai/python/framework/getting_started/starter_example/#adding-chat-history)

```text
UnserializableKeyWarning: Skipping serialization of known unserializable key: memory
```

如果练习只需要记住聊天历史，把同一个 `Memory` 实例传给两次运行。这是本项目 `llamaIndex-starter.py` 当前采用的写法。以下代码放在 `main()` 里的 `agent = build_agent()` 后面。

```python
from llama_index.core.memory import Memory

memory = Memory.from_defaults(session_id="logan-demo")

await agent.run(user_msg="My name is Logan", memory=memory)
response = await agent.run(user_msg="What is my name?", memory=memory)
print(str(response))
```

第二轮会带上第一轮的用户消息和模型回复。`session_id` 是会话标识。这个例子保留历史靠的是两轮显式共用同一个对象。

| 在本项目版本下的传法 | 第二轮的结果 |
| --- | --- |
| 两次只传同一个 `ctx` | 默认 `memory` 被跳过，历史未恢复 |
| 两次只传同一个 `memory` | 历史保留，未触发这条序列化警告 |
| 两次都传同一个 `ctx` 和 `memory` | 历史保留，复用 `ctx` 时仍可能出现警告 |

如果还需要复用工作流状态，可以用第三种写法。在 `Memory` 之外创建一次 `ctx = Context(agent)`，然后两轮都传 `ctx=ctx, memory=memory`。只需要多轮聊天时，直接共享 `Memory` 就足够了。项目示例验证的是同一进程内的连续调用。重启后还要恢复消息时，需要另外配置持久存储。

<a id="rag"></a>

## 2. 用一张图理解 RAG

```text
建索引时      本地文件 → Document → 切分成 Node → 生成向量 → 存入索引
                                                                    ↓
回答问题时    问题 → 生成查询向量 → 检索相关 Node → 带着原文片段生成答案
```

| 概念 | 可以怎样理解 |
| --- | --- |
| `Document` | 加载进来的原始文档及元数据，例如标题、文件名 |
| `Node` | 检索返回的片段，通常来自一段切分后的文本 |
| Embedding | 将文档片段或问题编码成可比较的向量 |
| `VectorStoreIndex` | 组织向量与片段的对应关系，提供创建检索器的入口 |
| Retriever | 按问题找候选片段，返回片段、分数和来源 |
| Query Engine | 先检索，再把找到的内容交给生成模型组织回答 |

**RAG 可以没有 Agent。** 例如「每次提问都查项目手册」是固定流程，直接使用 Query Engine 就够了。只有「模型要判断是查手册、查数据库还是计算」这样的任务才需要把检索包装成一个可选工具。

向量检索和回答生成通常由两个模型承担。现有的 `LLM_MODEL` 是聊天模型。接入真实检索时，用供应商支持的嵌入模型生成向量，同一个索引的文档和查询应使用一致的嵌入配置。

<a id="offline"></a>

## 3. 离线检索实验

把下面代码保存到根目录的 `llamaindex_retrieve_lab.py`。我们手动提供两个短 `TextNode`，省去读文件和切分。示例用三个固定词给文本生成三维向量，让你看到不同问题命中不同来源。真实嵌入模型会编码更多语义信息。

```python
import re

from llama_index.core import VectorStoreIndex
from llama_index.core.embeddings import BaseEmbedding
from llama_index.core.schema import TextNode


class TopicEmbedding(BaseEmbedding):
    @staticmethod
    def encode(text: str) -> list[float]:
        words = set(re.findall(r"[a-z]+", text.lower()))
        return [float(topic in words) for topic in ("fastapi", "sqlalchemy", "notes")]

    def _get_text_embedding(self, text: str) -> list[float]:
        return self.encode(text)

    def _get_query_embedding(self, query: str) -> list[float]:
        return self.encode(query)

    async def _aget_query_embedding(self, query: str) -> list[float]:
        return self.encode(query)


nodes = [
    TextNode(
        text="FastAPI exposes the chat endpoint and streams responses.",
        metadata={"source": "fastapi.txt"},
    ),
    TextNode(
        text="SQLAlchemy stores conversations and messages in SQLite.",
        metadata={"source": "storage.txt"},
    ),
]
embed_model = TopicEmbedding()
index = VectorStoreIndex(nodes, embed_model=embed_model)
retriever = index.as_retriever(similarity_top_k=1)

for question in ("Where is the FastAPI endpoint?", "How does SQLAlchemy store messages?"):
    hit = retriever.retrieve(question)[0]
    print(question)
    print(hit.node.metadata["source"], hit.node.get_content())
```

```powershell
uv run python .\llamaindex_retrieve_lab.py
```

第一题应命中 `fastapi.txt`，第二题应命中 `storage.txt`。整个过程只有检索，不调用聊天模型，也无需密钥。接入真实数据时，可以先用同样的方法检查 `retriever.retrieve(question)`。命中来源有误时，先看加载、切分和检索，再处理提示词。

<a id="query"></a>

## 4. 把本地笔记接成文档问答

### 准备数据和两套模型配置

在项目根目录建 `rag_notes/`，放两份 UTF-8 文本。例如 `fastapi.txt` 写「接口使用 SSE 发送增量事件」，`storage.txt` 写「SQLAlchemy 把会话和消息写入 SQLite」。练习时使用可以发给模型供应商的文本。嵌入请求会发送文档片段，生成请求会发送问题和检索到的内容。

保留原来的 `LLM_*`，另外在 `.env` 设置嵌入模型的三项参数。

```dotenv
EMBEDDING_MODEL=供应商提供的嵌入模型ID
EMBEDDING_BASE_URL=https://your-provider.example/v1
EMBEDDING_API_KEY=你的嵌入服务密钥
```

基础地址填写供应商文档给出的 API 基地址，客户端会拼接 `/embeddings`。如果两个模型使用同一个服务商和密钥，可以在本地把地址、密钥设置成相同的值。模型 ID 仍要分别填写。

### 读取、切分、检索并回答

把下面代码保存为根目录的 `llamaindex_rag_lab.py`。示例把模型分别传给索引和查询引擎，方便看清它们在哪里被使用。

```python
import os
from pathlib import Path

from dotenv import load_dotenv
from llama_index.core import SimpleDirectoryReader, VectorStoreIndex
from llama_index.core.node_parser import SentenceSplitter
from llama_index.embeddings.openai_like import OpenAILikeEmbedding
from llama_index.llms.openai_like import OpenAILike


root = Path(__file__).resolve().parent
load_dotenv(root / ".env")

embed = OpenAILikeEmbedding(
    model_name=os.environ["EMBEDDING_MODEL"],
    api_base=os.environ["EMBEDDING_BASE_URL"],
    api_key=os.environ["EMBEDDING_API_KEY"],
)
llm = OpenAILike(
    model=os.environ["LLM_MODEL"],
    api_base=os.environ["LLM_BASE_URL"],
    api_key=os.environ["LLM_API_KEY"],
    is_chat_model=True,
)
documents = SimpleDirectoryReader(
    root / "rag_notes", required_exts=[".txt"], encoding="utf-8-sig"
).load_data()
index = VectorStoreIndex.from_documents(
    documents,
    embed_model=embed,
    transformations=[SentenceSplitter(chunk_size=256, chunk_overlap=32)],
)
query_engine = index.as_query_engine(llm=llm, similarity_top_k=2)

response = query_engine.query("项目用什么方式向客户端发送增量内容？")
print(str(response))
for hit in response.source_nodes:
    print(hit.node.metadata.get("file_name"), hit.score)
    print(hit.node.get_content()[:160])
```

```powershell
uv run --locked --with "llama-index-embeddings-openai-like==0.5.0" python .\llamaindex_rag_lab.py
```

`--with` 为这次运行临时提供嵌入适配包。这一练习会请求嵌入和聊天接口。预期答案提到 SSE，来源列表里应能找到 `fastapi.txt` 及相关片段。`similarity_top_k=2` 表示最多取两个候选，来源列表可能包含相关程度不同的片段。`source_nodes` 给出这次查询使用的来源，是否支持每个断言还要对照回答和原文。

`chunk_size` 和 `chunk_overlap` 是按切分器的 token 计数设置的。块太短容易缺上下文，块太长可能带入大量无关内容。拿一组你知道答案的问题，比较每次命中的原文，再调整这两个值。

### 保存索引，避免每次启动都重新嵌入

上面的脚本每次运行都会建索引。小练习跑通后，可以在构建结束后保存索引。

```python
storage_dir = root / "rag_storage"
index.storage_context.persist(persist_dir=str(storage_dir))
```

下次先配置同样的 `embed` 和 `llm`，再用下面的代码代替读取文档与建索引的部分。

```python
from llama_index.core import StorageContext, load_index_from_storage

storage_dir = root / "rag_storage"
storage_context = StorageContext.from_defaults(persist_dir=str(storage_dir))
index = load_index_from_storage(storage_context, embed_model=embed)
query_engine = index.as_query_engine(llm=llm, similarity_top_k=2)
```

这能复用已经保存的文档向量。每个新问题仍要做查询嵌入和回答生成。文档更新后需要更新或重建索引。更换嵌入模型时也应重建，即便两个模型的向量维度相同。索引文件可能包含原文片段和文件路径，请按数据敏感程度存放。

#### 在本项目的 starter.py 中验证

[starter.py](../starter.py) 已把保存和加载合在一起。连续执行两次 `uv run python .\starter.py`。第一次看到 `[索引] 已保存`，下一次看到 `[索引] 已从 ... 加载`。两次都可以继续用检索工具回答问题。

- `storage/` 保存文档片段、索引结构和文档向量。加载时会复用文档向量，每个新问题仍会生成查询向量。
- 新索引的 `embedding-config.json` 记录嵌入模型名和接口地址，加载时用于检查配置是否一致。已有的旧索引如果缺少该文件，需要确认建索引时使用的模型和现在一致。
- 修改 `data/` 或更换嵌入配置后，可把 `storage/` 改名备份，再运行脚本重建。生成的索引可能包含原文片段，本项目已在 Git 中忽略 `storage/`。

#### storage 目录里的 JSON 各自做什么？

在 `starter.py` 中，`index.storage_context.persist(persist_dir=staged_dir)` 会调用各个存储组件的 `persist()` 方法，生成文档、索引、图和向量文件。框架写完这些文件后，项目代码再写 `embedding-config.json`，最后把临时目录移到 `storage/`。因此，在脚本里只看到一次显式的 JSON 写入。

| 文件 | 保存的内容 |
| --- | --- |
| `default__vector_store.json` | 文本片段的向量及关联 ID。收到问题时，LlamaIndex 用查询向量和这些已保存的向量做相似度比较。 |
| `docstore.json` | 文档片段的正文、元数据，以及片段和原文档之间的关系。检索命中后，可以取出原文片段和来源。 |
| `index_store.json` | 索引结构与片段 ID 的映射，用于 `load_index_from_storage()` 恢复索引。 |
| `graph_store.json` | 默认的图存储。在当前文本向量检索示例里，它只有一个空的 `graph_dict`。 |
| `image__vector_store.json` | 默认的图片向量存储。当前示例只索引文字，所以这里没有图片向量。 |
| `embedding-config.json` | 项目保存的嵌入模型名和接口地址，用于检查现有索引能否继续使用。 |

本次文章示例生成了 **22 个文本片段**，每个向量有 **1024 维**。片段数量会随数据和切分方式变化，向量维度由嵌入模型决定。再次运行时，`StorageContext.from_defaults(persist_dir=...)` 读取这些存储文件，`load_index_from_storage()` 恢复索引。检索流程是「问题转向量 → 找到候选片段 ID → 读取片段原文 → 交给聊天模型回答」。 [查看 starter.py](../starter.py)

<a id="choose"></a>

## 5. 什么时候选 LlamaIndex、LangChain 或 LangGraph？

`FunctionAgent` 和 `create_agent()` 都能运行模型工具循环。前者走 LlamaIndex Workflows，后者创建的是 LangGraph 图。两边都能访问外部数据，也都能组织多步执行。选型从**流程的难点**出发。

| 场景 | 从哪开始 | 选择理由 |
| --- | --- | --- |
| 每次提问都要查一批项目文档 | LlamaIndex Query Engine | 固定执行检索和回答，主要工作是加载、切分、过滤和核对来源 |
| 只是摘要、分类或字段抽取 | 直接调用 Chat Model | 输入和要执行的操作已经确定 |
| 模型要在查文档、查数据库和计算之间选择 | 已在使用的 Agent 框架 | `FunctionAgent` 和 `create_agent()` 都可以注册这几类工具 |
| 必须按确定顺序做权限检查、分支、人工确认或恢复 | LangGraph，或已有项目使用的 LlamaIndex Workflows | 把步骤和允许的转移显式写在工作流里 |
| Agent 已用 LangChain，文档索引已用 LlamaIndex | LangChain Agent 调用 LlamaIndex 检索工具 | 通过普通 Python 函数组合，保留一套 Agent 执行状态 |

### 现有项目里怎样组合？

例如，在 FastAPI 的 Agent 服务层保留 `create_agent()`，将第 3 节建好的检索器包装成工具。这样只有 Agent 认为需要资料时，才会触发检索。

```python
def search_notes(question: str) -> str:
    """按问题检索项目笔记，返回原文片段及来源。"""
    matches = retriever.retrieve(question)
    return "\n".join(
        f"{hit.node.metadata.get('source', 'unknown')}: {hit.node.get_content()}"
        for hit in matches
    )
```

把 `search_notes` 放进任一框架的 `tools` 列表即可。示例使用第 3 节的 `retriever`，如果换成真实文档索引，可以用 `index.as_retriever()` 并按其元数据字段调整来源。检索工具直接返回原文片段，最终回答由外层 Agent 生成。如果工具改为调用 Query Engine，Query Engine 已经额外做过一轮回答生成，设计时要计入延迟和调用成本。

多用户服务应在服务端按已验证的身份限定可检索的数据范围。SQLAlchemy 可以继续保存会话、权限和业务数据，向量索引负责查相关内容。

延伸阅读　[LangChain 快速学习文档](LangChain快速学习文档.md) · [FastAPI 快速学习文档](fastapi-quickstart.md) · [SQLAlchemy 快速学习文档](SQLAlchemy快速学习文档.md)

<a id="troubleshoot"></a>

## 6. 排错与练习

| 现象 | 先检查哪里 |
| --- | --- |
| `KeyError: 'EMBEDDING_MODEL'` | `.env` 路径和嵌入模型配置，注意脚本所在目录 |
| 安装了 LlamaIndex，但导入不了 `openai_like` | 确认报错的是 `llms` 还是 `embeddings` 的适配包，按对应示例启动 |
| `FunctionAgent` 报模型不支持函数调用 | 检查模型声明、供应商能力和实际返回的 `tool_calls` |
| 向量维度与索引不一致 | 检查文档和查询使用的嵌入模型，换模型后重建索引 |
| 找到相关文件，回答却跑题 | 打印命中的原文，检查片段是否真正回答了问题 |
| 复用 Context 后忘记上一轮，并出现内存序列化警告 | 检查两轮是否显式共用 Memory，见[多轮对话示例](#chat-history) |
| 没找到预期文件 | 检查读入目录、扩展名、编码、切分、索引新旧版本和筛选条件 |

1. **比较两个工具 Agent。** 用同一个 `.env` 模型和同一个乘法函数，分别观察 `FunctionAgent` 的执行事件和 LangChain `create_agent()` 的 `ToolMessage`。
2. **先评估检索。** 给两篇笔记各写两种问法，记录每题的预期文件和实际命中。第 3 节的关键词向量对同义词没有理解能力。换上真实嵌入模型后再对照命中情况。
3. **串起来。** 把检索器注册成工具，分别问一个项目问题和一道乘法题。确认哪个工具实际执行、返回了什么，再看最终回答。

### 官方资料

[LlamaIndex Python 文档](https://docs.llamaindex.ai/en/stable/) · [LlamaIndex Python 源码](https://github.com/run-llama/llama_index) · [LangChain Agents](https://docs.langchain.com/oss/python/langchain/agents) · [LangGraph](https://docs.langchain.com/oss/python/langgraph/overview)
