# LlamaIndex 快速学习文档｜按项目掌握核心用法

你已经在 `starter.py` 里跑通了带工具的 RAG。现在先弄清楚三件事：**数据怎样进索引、问题怎样找到原文、模型怎样用原文回答。** 这三件事能分别验证，排查时就知道该看哪一层。

## 先看这一页

| 优先级 | 学什么 | 学会的标志 |
| --- | --- | --- |
| **先掌握** | PDF／Markdown 加载 → 分块 → 向量 → 检索 → 回答 | 能解释 `Document`、`Node`、`Retriever` 和 `QueryEngine`，能单独打印检索到的原文 |
| **接着掌握** | 召回与重排、来源校验、索引保存与更新 | 能比较前 3 个片段是否命中，知道怎样检查依据和重载索引 |
| **按需求学** | Tool、`FunctionAgent`、`Memory` 和 `Context` | 需要模型在多个操作之间选择时，能确认它调了哪个工具、传了什么参数 |
| **有具体问题再查** | 混合检索、向量数据库、增量入库和多步 Workflow | 能先复现问题，再知道该换哪一层 |

| 你现在想做什么 | 从这里开始 |
| --- | --- |
| 对照现有代码，弄明白最小 RAG | [1 · RAG 的两段数据流](#rag) |
| 不用密钥，先看不同问题命中哪些片段 | [2 · 离线检索实验](#offline) |
| 用项目的真实索引查原文，验证保存和加载 | [3 · 文档问答与持久化](#query) · [只查原文](#retrieve-only) |
| 学会读 PDF、MD 和选分块方法 | [文档加载](#formats) · [分块策略](#chunking) |
| 让正确段落排得更靠前 | [召回和重排](#rerank) · [混合文档小任务](#retrieval-lab) |
| 让模型决定是否检索，并加上会话记忆 | [4 · FunctionAgent](#agent) · [多轮对话](#chat-history) |
| 在 LlamaIndex、LangChain 和 LangGraph 之间选 | [5 · 框架选型](#choose) |
| 回答不准、检索不准或准备进阶 | [6 · 排错与评估](#troubleshoot) |

**最短学习顺序**　先读第 1 节，再做 [只查原文](#retrieve-only)。之后运行现有 `starter.py`，把模型的最终回答和检索片段对上。等你需要让模型在检索和计算之间选择，再看第 4 节。想掌握数据处理与检索质量，可以直接做第 7 节小任务。还没配模型密钥时，可以先做第 2 节。

示例以本项目的 Python 3.12、LlamaIndex 0.14.26 为基线。命令在项目根目录的 PowerShell 执行。

<a id="rag"></a>

## 1. 用一张图理解 RAG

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

### 对照 starter.py，认出每一层

| 看到的代码 | 这一步在做什么 | 出问题先看什么 |
| --- | --- | --- |
| `SimpleDirectoryReader(...).load_data()` | 读取文件并得到 `Document` | 路径、编码、文件是否读到了 |
| `SentenceSplitter` | 把文档切成可以检索的片段。`starter.py` 使用默认切分，笔记示例显式配置了切分参数 | 同一条事实是否被切开，有没有标题或文件名等元数据 |
| `OpenAILikeEmbedding` | 给文档片段和问题生成向量，使用 `EMBEDDING_MODEL` | 模型、接口、向量维度是否与已有索引一致 |
| `VectorStoreIndex.from_documents(...)` | 组织片段和向量，返回能创建检索器的索引 | 首次建库是否成功，加载是否指向预期版本 |
| `index.as_retriever()` → `retrieve()` | 查候选片段，返回 `NodeWithScore` | 命中的原文能不能直接回答问题 |
| `index.as_query_engine(llm=llm)` → `query()` / `aquery()` | 检索后，把片段交给 `LLM_MODEL` 组织答案 | 先核对 `response.source_nodes`，再看答案是否忠于原文 |
| `FunctionAgent(tools=[...])` | 模型先选择要不要查资料，选中后才调用检索工具 | `ToolCall` 是否出现、参数是否正确、工具返回什么 |

`VectorStoreIndex` 是代码里组织索引的入口。底层 Vector Store 负责保存向量、查相似片段。项目当前用本地 JSON 文件保存数据。文档少时，这套结构已经可以独立跑通。以后需要多个服务实例访问同一索引，或者需要数据库端过滤、混合检索，再挑符合需求的向量数据库。

**分清建索引和回答问题。** 建索引会给文档片段生成向量。一次查询通常只需要给新问题做嵌入，再根据命中的片段调用聊天模型。只有改了文档、切分逻辑或嵌入配置，才需要更新相应的索引。项目把 `embed_model` 和 `llm` 显式传入，便于看清不同阶段用了哪个模型。LlamaIndex 的 `Settings` 提供全局默认配置，某一步漏传参数时可能回退到默认适配器。

### 三个层次各做哪一步

- **Retriever** 只返回候选片段。先用它检查资料是否能找到。
- **Query Engine** 把检索和回答生成串起来。回答生成这一步由 Response Synthesizer 根据检索片段组装上下文并调用聊天模型。固定的文档问答通常用这一层就够了。
- **Agent** 在 Query Engine 外面决定是否查资料、是否同时调用其他工具。业务规定必须检索时，可以直接调用 Query Engine。 [FunctionAgent 工具选择机制](FunctionAgent工具选择机制.md)

<a id="offline"></a>

## 2. 离线检索实验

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

## 3. 把本地笔记接成文档问答

<a id="formats"></a>

### PDF 和 Markdown 要怎么读？

入库的第一步是**检查加载后的正文和元数据**。先抽查几个页面或章节，再开始生成向量。否则读取阶段丢掉的文字，后面的嵌入和重排都找不回来。

| 文件 | 本项目可用的读取方式 | 入库前先检查什么 |
| --- | --- | --- |
| 文本型 PDF | `PDFReader(return_full_document=False).load_data(file=...)` 按页产生 `Document`，保留 `file_name` 和 `page_label` | 是否提取到正文，页码是否能对上。多栏、表格、页眉页脚要对照原页检查顺序 |
| 扫描件 PDF | 先 OCR，再把带文字层的 PDF 或 OCR 结果送进索引 | OCR 有没有漏掉数字、编号、单位和表头。页图能打开，文字提取仍可能为空 |
| Markdown | 用 `Path.read_text(encoding="utf-8-sig")` 读文件，构造带 `file_name` 的 `Document`；再用 `MarkdownNodeParser` 按标题拆章节 | 确认标题、代码块、列表、表格还在，并检查 `header_path` 是否提供了需要的父章节上下文 |
| 混合目录 | 统一入口可用 `SimpleDirectoryReader`，按扩展名选读取器；需要控制 PDF 分页时，可显式提供 `file_extractor={".pdf": PDFReader(return_full_document=False)}` | 逐个格式核实读取结果。LlamaIndex 基础包和文件读取适配包是独立依赖 |

本仓库的 PDF 练习用 `llama-index-readers-file==0.8.0`，可通过 `uv run --locked --with "llama-index-readers-file==0.8.0" ...` 临时使用。这个读取器依靠 PDF 的文字提取功能。遇到扫描页或复杂版式，先用适合的 OCR 或版面解析工具处理，再传给 LlamaIndex。

检查元数据时，至少保留**文件名和定位信息**。PDF 用页标签，Markdown 用父标题路径和片段首行标题。检索结果里拿到了这些字段，回答才能指向正确来源。检索内部返回的片段 ID 适合调试，读者更需要文件名、页码或章节名。

<a id="chunking"></a>

### 分块策略要围绕「一个片段能不能回答一题」

| 情况 | 先用什么策略 | 怎样判断要调整 |
| --- | --- | --- |
| 一般 PDF 正文或 TXT | 按页保留来源，再用 `SentenceSplitter` 按段落和句子切分 | 同一个条件或例外落在页边界时，回看相邻页。每页单独入库时，块 overlap 不会跨页 |
| 有清晰标题的 Markdown | 先按标题拆成章节。对超长章节再用 `SentenceSplitter` 控制长度 | 如果所有章节都挤在一个候选里，或片段只有半个条件，就回看标题边界和长度 |
| 规则表、代码块或参数列表 | 尽量保留表头和对应行，或函数签名和示例。必要时先把该结构单独整理成 `Document` | 片段只剩数字却看不出单位，或只剩代码却看不出用途，说明结构被拆散了 |
| 查询通常要关联前因后果 | 先用小块召回，命中后补相邻片段或上级章节，最后再交给聊天模型 | 判断原文证据是否完整，以及补进去的内容是否带来无关上下文 |

`chunk_size` 和 `chunk_overlap` 按分词器的 token 计数，元数据也可能占用可用空间。可以从 **256/32** 开始，和 **512/64** 用同一组问题比较。这里的数值是实验起点。块太小容易丢条件，太大容易把相关内容淹没，重叠过大则会产生很多近似片段，让前几个候选挤在同一段。中文、表格、代码的 token 分布不同，试验时直接打印切好的片段比猜参数更可靠。

**改切分就重建索引。** 查询时修改 `similarity_top_k` 或添加重排可以复用原索引。改变切分策略会改变 `Node`，需要给新片段生成向量。本项目的 `storage/` 不会自动发现所有源文件和切分配置变化，做对照实验时用独立目录或新建内存索引。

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
uv run --locked python .\llamaindex_rag_lab.py
```

项目已声明嵌入适配包，直接按锁文件运行即可。这一练习会请求嵌入和聊天接口。预期答案提到 SSE，来源列表里应能找到 `fastapi.txt` 及相关片段。`similarity_top_k=2` 表示最多取两个候选，来源列表可能包含相关程度不同的片段。`source_nodes` 给出这次查询使用的来源，是否支持每个断言还要对照回答和原文。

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

<a id="retrieve-only"></a>

### 只查原文，验证项目索引

把下面代码保存到根目录的 `retrieve_only_lab.py`。它复用 `starter.py` 的索引和 `.env` 配置，直接打印相似片段。首次运行如果没有 `storage/`，会先构建索引。已有索引时，这个脚本只请求问题的嵌入向量。

```python
import os
from pathlib import Path

from dotenv import load_dotenv
from llama_index.embeddings.openai_like import OpenAILikeEmbedding

from starter import load_or_build_index


root = Path(__file__).resolve().parent
load_dotenv(root / ".env")
embed_model = OpenAILikeEmbedding(
    model_name=os.environ["EMBEDDING_MODEL"],
    api_base=os.environ["LLM_BASE_URL"],
    api_key=os.environ["LLM_API_KEY"],
)
index = load_or_build_index(root, embed_model)
retriever = index.as_retriever(similarity_top_k=3)

question = "What did Paul Graham do in college?"
for hit in retriever.retrieve(question):
    print(hit.node.metadata.get("file_name"), hit.score)
    print(hit.node.get_content()[:300])
```

```powershell
uv run python .\retrieve_only_lab.py
```

先确认预期文章是否出现，再看返回片段里有没有明确讲到大学经历。这个项目只有一篇文章，**看到文件名只是第一步**，最重要的是片段本身包含答案。`similarity_top_k=3` 最多取三个候选。相似度用来比较当前检索结果，分数高不能保证原文回答了问题。

<a id="agent"></a>

## 4. 需要模型选择工具时再用 FunctionAgent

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

现有脚本已经会打印工具事件。把过程缩成下面几行，就能看清如何从处理器里读取工具结果。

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

例如，在 FastAPI 的 Agent 服务层保留 `create_agent()`，将第 2 节建好的检索器包装成工具。这样只有 Agent 认为需要资料时，才会触发检索。

```python
def search_notes(question: str) -> str:
    """按问题检索项目笔记，返回原文片段及来源。"""
    matches = retriever.retrieve(question)
    return "\n".join(
        f"{hit.node.metadata.get('source', 'unknown')}: {hit.node.get_content()}"
        for hit in matches
    )
```

把 `search_notes` 放进任一框架的 `tools` 列表即可。示例使用第 2 节的 `retriever`，如果换成真实文档索引，可以用 `index.as_retriever()` 并按其元数据字段调整来源。检索工具直接返回原文片段，最终回答由外层 Agent 生成。如果工具改为调用 Query Engine，Query Engine 已经额外做过一轮回答生成，设计时要计入延迟和调用成本。

多用户服务应在服务端按已验证的身份限定可检索的数据范围。SQLAlchemy 可以继续保存会话、权限和业务数据，向量索引负责查相关内容。

延伸阅读　[LangChain 快速学习文档](LangChain快速学习文档.md) · [FastAPI 快速学习文档](fastapi-quickstart.md) · [SQLAlchemy 快速学习文档](SQLAlchemy快速学习文档.md)

<a id="troubleshoot"></a>

## 6. 排错、评估与进阶

| 现象 | 先检查哪里 |
| --- | --- |
| `KeyError: 'EMBEDDING_MODEL'` | `.env` 路径和嵌入模型配置，注意脚本所在目录 |
| 加上 `--rerank` 后聊天接口返回 401 | 核对 `LLM_*` 配置及终端变量，见[重排认证排查](#rerank-401) |
| 安装了 LlamaIndex，但导入不了 `openai_like` | 确认报错的是 `llms` 还是 `embeddings` 的适配包，按对应示例启动 |
| `FunctionAgent` 报模型不支持函数调用 | 检查模型声明、供应商能力和实际返回的 `tool_calls` |
| 向量维度与索引不一致 | 检查文档和查询使用的嵌入模型，换模型后重建索引 |
| 找到相关文件，回答却跑题 | 打印命中的原文，检查片段是否真正回答了问题 |
| 复用 Context 后忘记上一轮，并出现内存序列化警告 | 检查两轮是否显式共用 Memory，见[多轮对话示例](#chat-history) |
| 没找到预期文件 | 检查读入目录、扩展名、编码、切分、索引新旧版本和筛选条件 |

1. **比较两个工具 Agent。** 用同一个 `.env` 模型和同一个乘法函数，分别观察 `FunctionAgent` 的执行事件和 LangChain `create_agent()` 的 `ToolMessage`。
2. **先评估检索。** 给两篇笔记各写两种问法，记录每题的预期文件和实际命中。第 2 节的关键词向量对同义词没有理解能力。换上真实嵌入模型后再对照命中情况。
3. **串起来。** 把检索器注册成工具，分别问一个项目问题和一道乘法题。确认哪个工具实际执行、返回了什么，再看最终回答。

<a id="rerank-401"></a>

### 加上 --rerank 后，为什么聊天接口报 401？

检索练习分两次请求模型服务。先看报错日志里的请求路径，就知道要查哪套配置。 [查看检索练习脚本](../rag_retrieval_lab.py)

| 请求路径 | 练习中负责什么 | 会读取的配置 |
| --- | --- | --- |
| `/embeddings` | 给文档片段和问题生成向量 | `EMBEDDING_BASE_URL`、`EMBEDDING_API_KEY`、`EMBEDDING_MODEL` |
| `/chat/completions` | 开启 `--rerank` 后，`LLMRerank` 用聊天模型给候选片段重新评分 | `LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL` |

如果终端已经打印「向量排序前 3」，随后在 `reranker.postprocess_nodes(...)` 报 `401 Unauthorized`，就先核对 **聊天接口的密钥和地址**。即使两个接口走同一个供应商，也可能配置了两把不同的密钥。嵌入请求通过了，聊天接口的认证仍需单独验证。

在报错的同一个 PowerShell 终端里检查有没有设置同名环境变量。下面只会显示 `True` 或 `False`。

```powershell
Test-Path Env:LLM_API_KEY
```

`Test-Path Env:LLM_API_KEY` 没有缓存。它每次都检查当前 PowerShell 进程里是否存在这个变量。返回 `True` 只说明变量存在，密钥是否有效还要看服务端的响应。

终端里的环境变量和磁盘上的 `.env` 各有独立的值。比如终端里早先设置了一个旧密钥，随后在 `.env` 里换成新密钥，当前终端里的值仍是旧的。通过 `uv run` 启动的 Python 会继承终端环境。`load_dotenv()` 默认保留已有变量，所以这次请求可能仍用旧密钥。

确认要使用 `.env` 里的密钥时，可以清除当前终端的变量，再重跑。以下命令只影响当前终端。

```powershell
Remove-Item Env:LLM_API_KEY
uv run python .\rag_retrieval_lab.py --by-heading --rerank
```

这次复查时，用当前 `.env` 单独调用聊天接口成功。再用两段虚构文本走 `OpenAILike → LLMRerank` 也成功返回了重排结果。原来那次 401 的具体触发原因没有确认。排查时可以先发一句测试文本验证聊天接口，再测实际重排，避免一开始重复跑整份语料。

### 用几道小题区分「检索没找到」和「模型答偏了」

先准备几道你能在原文中核实的问题，再加一道文章里没答案的问题。测试时按下面的顺序定位。

| 检查项 | 怎么判断 | 异常时优先改什么 |
| --- | --- | --- |
| 检索命中 | 在 `Retriever` 返回的前几个片段里找支持答案的原文 | 核对数据和索引版本，再试切分大小、问题表述或检索候选数量 |
| 回答有依据 | 对照 `source_nodes` 和原文，核实回答中的每个关键断言 | 调整生成时的上下文和回答规则，要求找不到依据时说资料不足 |
| 工具确实执行 | 混合题查看 `ToolCall`、`ToolCallResult` 和检索来源 | 改清楚工具的用途或参数，先确认服务端返回结构化工具调用 |
| 更新有效 | 改一条测试文档，重建或更新索引，再问同一个问题 | 检查是否还在加载旧 `storage/`，确认切分和嵌入配置一致 |

<a id="rerank"></a>

### 怎么提高检索命中率？先看候选，再看顺序

**召回**是先从索引里取若干候选。**重排**是在这些候选里按与当前问题的相关程度重新打分。排查时先看目标原文有没有进入候选，再看它排得够不够靠前。

| 现象 | 先尝试什么 |
| --- | --- |
| 正确段落没被加载、文本乱码，或者答案和条件被切到两块 | 先修读取和分块，检查原文与元数据 |
| 正确段落不在前 6 个候选 | 确认索引已更新、文档和查询使用同一嵌入配置，再尝试扩大候选数或改善查询。遇到精确错误码、术语、产品名，试关键词或混合检索 |
| 正确段落在第 4 到第 6 名，生成时只能用前 3 条 | 保留候选池，再用重排选出最相关的 3 条 |
| 前几名都是同一个段落的重复版本 | 检查重叠长度，必要时按来源和片段去重，把候选位置留给不同证据 |
| 候选里已有答案，最终仍答错 | 优先检查传入 LLM 的片段、提示词与回答生成。可要求无依据时说明资料不足 |

### 同一批候选做重排对照

LlamaIndex 自带 `LLMRerank`。它会把问题和候选文本交给已有的聊天模型重新评分。小任务用它观察重排结果。上线时，也可以比较专用 reranker 的准确率、速度和成本。

```python
from llama_index.core.postprocessor import LLMRerank

# 复用已创建的 index、llm 和当前问题 question。
candidates = index.as_retriever(similarity_top_k=6).retrieve(question)
before = candidates[:3]
reranker = LLMRerank(llm=llm, choice_batch_size=6, top_n=3)
after = reranker.postprocess_nodes(candidates, query_str=question)
```

这里比较的是同一批候选的重排前后，`6` 是候选池大小，`3` 是最终保留数。重排加了一次模型评分过程，可能提高前几名的质量，也有额外延迟。向量相似度和重排分数含义不同，优先比较**正确证据的排名**。实际问答可把同一个重排器通过 `index.as_query_engine(llm=llm, similarity_top_k=6, node_postprocessors=[reranker])` 挂入查询引擎。

**命中和回答分开打分。** 对有答案的题，前 3 个结果里至少有一个能支持答案，就记一次 `Hit@3`。命中率用「命中题数 ÷ 有答案的题数」。也可以记录首个正确片段的名次，区分同样命中但排序有差异的情况。对文档中无答案的题，单独观察最终回答是否明确说明资料不足。向量检索通常仍会给出相似片段，所以这一类题不要混入 `Hit@3` 的分母。

### 什么时候需要查进阶功能？

| 遇到的问题 | 再学习什么 |
| --- | --- |
| 想成批加载和更新文档，避免每次全量处理 | `IngestionPipeline`、转换缓存、文档 ID 和增量更新 |
| 必须按文件、类别或用户范围查资料 | Node 元数据和检索过滤。用户范围由服务端先验证，再构造过滤条件 |
| 专有名词经常漏掉，改写问法也不稳定 | 关键词与向量的混合检索，先确认底层存储支持所需模式 |
| 候选片段大多相关，但正确原文常排在后面 | Reranker 对候选重新排序。原文没进入候选时，先改召回 |
| 文档或请求变多，需要独立管理索引 | 按规模和过滤需求评估向量数据库，继续保留真实问答测试集 |
| 每次请求都有规定步骤、分支或审批 | 显式 Workflow。模型自主选择工具时，继续用 `FunctionAgent` |
| 想查耗时、成本或质量退化 | 记录建索引、查询嵌入、检索、模型回答和工具调用的用量，再用固定试题比较变更前后 |

<a id="retrieval-lab"></a>

## 7. 小任务｜给入职手册做一次检索体检

**任务目标**　用同一组问题比较 PDF／Markdown 的加载效果、两组分块和是否重排。交付一张对照表，选一道命中变化明显的题，贴出正确片段和你对变化原因的解释。

### 准备三个小文件

在项目根目录新建 `rag_lab_data/`。内容可以照下面写。PDF 用编辑器导出为两页，确认能选中文本。在你已有的 `data/` 之外单独做这个实验。

| 文件 | 放进去的内容 |
| --- | --- |
| `network.md` | `# 网络指引`。`## 访客 Wi-Fi` 写「网络名 Guest-Lab，临时密码由前台发放」。`## 员工 VPN` 写「登录需要 MFA，动态码每 30 秒更新」。 |
| `rules.pdf` 第 1 页 | 「参会交通费单笔上限 300 元，超额需部门主管审批。住宿发票请按住宿规则单独提交。」 |
| `rules.pdf` 第 2 页 | 「检索服务每周三 22:00 至 22:30 例行维护。维护期间可以查看已有报告，但无法提交新查询。」 |
| `faq.md` | `# 常见问题`。`## 住宿报销` 写「住宿每晚上限 500 元，交通费用按另一份规则处理」。`## 提交失败` 写「ERR-204 表示索引尚未刷新，等待 5 分钟后重试；ERR-240 表示没有权限」。 |

给每个章节追加一到两段相关但不直接回答问题的说明，例如报销提交渠道、办公网络用途或维护后的通知方式。先保留上表里的关键句。材料太短时，各种分块可能得到相同结果，这是正常现象。你可以再增加长段和干扰段，观察参数变化。

| 验收问题 | 正确证据应来自哪里 |
| --- | --- |
| 来访同事用手机上网，连哪个网络，到哪里拿口令？ | `network.md` 的访客章节，网络名和领取地点都要有 |
| 出差参会打车花了 320 元，需要谁批准？ | `rules.pdf` 第 1 页，交通上限和超额规则 |
| 周三 22:15 能提交新查询吗？ | `rules.pdf` 第 2 页，维护时间和限制 |
| ERR-204 怎么处理？ | `faq.md`，等待 5 分钟后重试，要与 ERR-240 区分 |
| 公司的带薪年假有多少天？ | 无证据。留作回答阶段的测试，不计入前四题的 `Hit@3` |

### 用这份脚手架跑对照

将以下脚本保存为根目录的 `rag_retrieval_lab.py`。它使用项目已有的 `.env`，为嵌入和聊天分别读取地址、密钥、模型 ID，使用 `EMBEDDING_MODEL` 和 `LLM_MODEL`。向量索引保留在本次进程里，练习会重新嵌入小型语料，并可能调用聊天模型评分。只使用可以发给供应商的实验文本。

```python
import argparse
import os
from pathlib import Path

from dotenv import load_dotenv
from llama_index.core import Document, VectorStoreIndex
from llama_index.core.node_parser import MarkdownNodeParser, SentenceSplitter
from llama_index.core.postprocessor import LLMRerank
from llama_index.embeddings.openai_like import OpenAILikeEmbedding
from llama_index.llms.openai_like import OpenAILike
from llama_index.readers.file import PDFReader


QUESTIONS = [
    "来访同事用手机上网，连哪个网络，到哪里拿口令？",
    "出差参会打车花了 320 元，需要谁批准？",
    "周三 22:15 能提交新查询吗？",
    "ERR-204 怎么处理？",
]


def show_hits(label, hits):
    print(f"  {label}")
    for rank, hit in enumerate(hits, start=1):
        meta = hit.node.metadata
        location = meta.get("page_label") or meta.get("header_path") or ""
        excerpt = " ".join(hit.node.get_content().split())[:180]
        print(f"  {rank}. {meta.get('file_name')} {location} | {excerpt}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--chunk-size", type=int, default=256)
    parser.add_argument("--overlap", type=int, default=32)
    parser.add_argument("--by-heading", action="store_true")
    parser.add_argument("--rerank", action="store_true")
    args = parser.parse_args()

    root = Path(__file__).resolve().parent
    load_dotenv(root / ".env")
    folder = root / "rag_lab_data"
    pdf_files = sorted(folder.glob("*.pdf"))
    md_files = sorted(folder.glob("*.md"))
    if not pdf_files or not md_files:
        parser.error("请在 rag_lab_data 里放好 PDF 和 Markdown 文件")

    pdf_reader = PDFReader(return_full_document=False)
    pages = [page for path in pdf_files for page in pdf_reader.load_data(file=path)]
    for page in pages:
        if not page.text.strip():
            print("空白或无文字层，请检查", page.metadata)

    markdown = [
        Document(
            text=path.read_text(encoding="utf-8-sig"),
            metadata={"file_name": path.name},
        )
        for path in md_files
    ]
    sections = MarkdownNodeParser().get_nodes_from_documents(markdown) if args.by_heading else markdown
    splitter = SentenceSplitter(chunk_size=args.chunk_size, chunk_overlap=args.overlap)
    nodes = splitter.get_nodes_from_documents([*pages, *sections])
    print(f"读取 {len(pages)} 个 PDF 页面、{len(markdown)} 个 MD 文件，得到 {len(nodes)} 个片段")

    embed_model = OpenAILikeEmbedding(
        model_name=os.environ["EMBEDDING_MODEL"],
        api_base=os.environ["EMBEDDING_BASE_URL"],
        api_key=os.environ["EMBEDDING_API_KEY"],
    )
    index = VectorStoreIndex(nodes, embed_model=embed_model)
    retriever = index.as_retriever(similarity_top_k=6)

    reranker = None
    if args.rerank:
        llm = OpenAILike(
            model=os.environ["LLM_MODEL"],
            api_base=os.environ["LLM_BASE_URL"],
            api_key=os.environ["LLM_API_KEY"],
            is_chat_model=True,
        )
        reranker = LLMRerank(llm=llm, choice_batch_size=6, top_n=3)

    for question in QUESTIONS:
        print(f"\n问题 {question}")
        candidates = retriever.retrieve(question)
        show_hits("召回候选", candidates)
        show_hits("向量排序前 3", candidates[:3])
        if reranker is not None:
            show_hits("重排前 3", reranker.postprocess_nodes(candidates, query_str=question))


if __name__ == "__main__":
    main()
```

在 PowerShell 依次执行。每一步尽量只改一个因素，才看得出哪项变化有用。

```powershell
uv run --locked --with "llama-index-readers-file==0.8.0" python .\rag_retrieval_lab.py
uv run --locked --with "llama-index-readers-file==0.8.0" python .\rag_retrieval_lab.py --by-heading
uv run --locked --with "llama-index-readers-file==0.8.0" python .\rag_retrieval_lab.py --by-heading --chunk-size 512 --overlap 64
uv run --locked --with "llama-index-readers-file==0.8.0" python .\rag_retrieval_lab.py --by-heading --rerank
```

### 交作业时只需要三样东西

1. **一张成绩表。** 前四题分别记录正确证据是否进候选、原始前 3 是否命中、重排前 3 是否命中。例如 `3/4`。按标题和调大分块的两轮都跟上一轮对照；重排用第四条命令里的同一批候选做前后对照。
2. **一道错题分析。** 选一题贴出正确证据、排序结果和你改了哪项配置。如果正确片段从未出现，说清楚是否是读取、分块或召回的问题。如果它进了候选却排得靠后，再看重排的变化。结果打平也可以交，说明哪一步打平以及原因。
3. **一条可查的来源。** 任选一题写一句答案，标记 PDF 页标签或 Markdown 标题。再把年假题接进 Query Engine，要求只依据片段回答，证据不足就说明找不到。核对模型是否遵守这个规则。

## 官方资料

[LlamaIndex Python 文档](https://docs.llamaindex.ai/en/stable/) · [LlamaIndex Python 源码](https://github.com/run-llama/llama_index) · [LangChain Agents](https://docs.langchain.com/oss/python/langchain/agents) · [LangGraph](https://docs.langchain.com/oss/python/langgraph/overview)
