# FunctionAgent 怎么知道该调用哪个工具？

用项目中 [starter.py](../starter.py) 的两个工具来看这个问题。`search_documents` 查 Paul Graham 的文章，`multiply` 做乘法。模型接到 `What did the author do in college?` 时，为什么会选查文章的工具？

## 1. 模型看到了哪些信息？

在第一次调用模型之前，`FunctionAgent` 会把用户问题、系统提示词和工具定义一起发给模型。

| 信息 | starter.py 里的例子 | 对选择工具有什么用 |
| --- | --- | --- |
| 用户问题 | `What did the author do in college?` | 提问者要查作者上大学时的经历 |
| 系统提示词 | `Use search_documents for the essay and multiply for arithmetic.` | 给出文章问题和计算问题分别适用的工具 |
| 工具说明 | `Answer questions about Paul Graham's essay using the document index.` | 说明当前可查的文章是谁写的，以及工具能提供什么 |
| 参数结构 | `search_documents(query: str)`、`multiply(a: float, b: float)` | 说明选定工具后应该提供哪些参数 |

`tools=[multiply, search_documents]` 注册了两个 Python 函数。LlamaIndex 根据函数名、说明和类型标注生成工具定义。`is_function_calling_model=True` 声明当前模型支持工具调用，实际调用还取决于模型服务能否返回结构化的工具请求。

## 2. 为什么会选 search_documents？

模型根据提示词和工具说明推断，`the author` 指的是这篇文章的作者，而大学经历属于文章问题。它可能生成下面这条工具请求。这里用简化格式展示工具名和参数。

```json
{
  "name": "search_documents",
  "args": {"query": "What did Paul Graham do in college?"}
}
```

**模型选工具时还没查文章。** 它先根据文字描述选 `search_documents`，还可能把原问题改写成更适合检索的查询。如果有多篇文章，`the author` 就可能指代不清。把问题写成 `According to Paul Graham's essay, what did he do in college?`，模型更容易选对工具和查询参数。

## 3. 选中工具之后发生什么？

```text
模型提出工具名和参数
          ↓
FunctionAgent 按名称找到已注册的 Python 函数并执行
          ↓
search_documents → query_engine.aquery(query) → 检索原文片段并生成回答
multiply         → 计算并返回数字
          ↓
FunctionAgent 把工具结果交回模型
          ↓
模型可以继续请求工具，也可以给出最终回答
```

天气或计算函数直接返回结果。这个项目的 `search_documents` 则调用了 Query Engine，Query Engine 会先检索，再调用聊天模型生成一段回答。随后外层 Agent 可以把这段回答和其他工具的结果合在一起。对原始问题 `What did the author do in college? Also, what's 7 * 8?`，同一轮运行可能先后或同时请求两个工具，具体顺序由模型和执行流程决定。

## 4. 从日志验证工具真的执行了

在项目根目录运行现有脚本。

```powershell
uv run python .\starter.py
```

| 日志 | 能确认什么 |
| --- | --- |
| `[工具调用] search_documents` | Agent 收到了检索工具请求，后面显示本次查询参数 |
| `[检索来源] paul_graham_essay.txt` | 查询命中了这篇文章的片段 |
| `[工具结果] search_documents` 或 `[工具结果] multiply` | 对应的 Python 工具返回了结果 |
| `[工具错误]` | 工具执行失败，应先看错误内容 |
| `[最终回答]` | 模型交给用户的回复，可以对照工具结果检查 |

想对照选择行为，可以在 `main()` 里把 `user_msg` 分别换成只问文章、只问乘法、同时问两件事。看 `[工具调用]` 的参数是否贴合问题，再看 `[工具结果]` 是否支持最终答案。

如果一条业务规则要求**每次都查原文**，可以在代码里直接调用 `query_engine.aquery(question)`。让模型选择工具适合有多种执行路径、需要根据问题取舍的任务。 [LlamaIndex 快速学习文档](LlamaIndex快速学习文档.md)
