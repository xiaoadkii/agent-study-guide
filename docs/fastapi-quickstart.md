# FastAPI 快速上手｜从第一个请求到 Agent 对话接口

学完这篇指南，你可以读懂一个请求从哪里取值、为什么校验失败，并独立写出带身份验证、普通响应和流式响应的对话接口。

| 目标 | 阅读顺序 |
| --- | --- |
| 用现有代码练手 | [1 · 发请求](#requests) → [2 · 参数与校验](#validation) |
| 做一个能运行的对话服务 | [3 · 单文件示例](#demo) → [4 · 调用与调试](#try) |
| 把接口组织好 | [5 · 路由和依赖](#routing) → [6 · 响应与错误](#errors) |
| 准备接入真实模型 | [7 · 异步和资源](#async) → [8 · 流式输出](#stream) → [9 · 工具与状态](#agent) |
| 检查是否学会 | [10 · 自动测试与练习](#tests) |

示例基于本仓库的 Python 3.12、FastAPI 0.168.1 和 Pydantic 2。命令在项目根目录执行。第 1 节使用现有的 [main.py](../main.py)，第 3 节是独立练习，使用模拟回复，无需模型账号或 API Key。

<a id="requests"></a>

## 1. 先发一个同时带三种参数的请求

按 [README](../README.md) 安装 uv 后，打开第一个 PowerShell 窗口。

```powershell
uv sync --locked
uv run fastapi dev --port 8001
```

打开 [Swagger UI](http://127.0.0.1:8001/docs)，找到 `PUT /update_items/{item_id}`，点击 **Try it out**。也可以直接在第二个 PowerShell 窗口执行以下命令。

```powershell
$base = "http://127.0.0.1:8001"
$body = @{ name = "Book"; price = 10; tax = 1.5 } | ConvertTo-Json
Invoke-RestMethod -Method Put -Uri "$base/update_items/7?q=demo" -ContentType "application/json" -Body $body
```

对照项目中的函数签名，看 FastAPI 如何填入每个参数。

```python
@app.put("/update_items/{item_id}")
async def update_item(item_id: int, item: Item, q: str | None = None):
    result = {"item_id": item_id, **item.model_dump()}
    if q:
        result.update({"q": q})
    return result
```

| 参数 | 从哪里取值 | 处理结果 |
| --- | --- | --- |
| `item_id: int` | 路径模板里的 `{item_id}` | 字符串 `"7"` 转为整数 `7` |
| `q` | 问号后的 `q=demo` | 得到 `"demo"`，省略时为 `None` |
| `item: Item` | 整个 JSON 请求体 | 校验后得到 `Item` 实例，能访问 `item.price` |

响应里的 `description` 来自模型默认值。这个练习只组装返回值，没有把更新写入数据库。

```json
{"item_id":7,"name":"Book","description":null,"price":10.0,"tax":1.5,"q":"demo"}
```

### 换几个 URL 做对照

把下面的路径接到 `http://127.0.0.1:8001` 后，在浏览器访问。地址栏适合发 GET，带请求体的 POST、PUT 可以用 Swagger UI。

| GET 路径 | 预期结果 | 观察点 |
| --- | --- | --- |
| `/items/7` 与 `/items/abc` | 前者返回整数 7，后者 422 | 匹配后才校验类型 |
| `/items/me` 与 `/items/me?item_id=7` | 前者 422，后者返回 `{"item_id":"7"}` | 固定路径没有占位符，函数还声明了必填查询参数 |
| `/query?skip=1&limit=1` | `[{"item_name":"Bar"}]` | 分页参数有默认值，还可以限制范围 |
| `/items2/7?short=yes` | 仅返回 `item_id` | `yes` 被解析成布尔真值 |
| `/items7/?q=foo&q=bar` | `{"q":["foo","bar"]}` | `Query()` 收集重复参数 |
| `/model/lenet` | 模型名与说明 | `StrEnum` 限制合法取值 |
| `/items8/?id=bad` 与 `/items8/?id=isbn-0` | 前者 422，后者 200 且 `name` 为 `null` | 前缀合法和记录存在是两个条件 |

<a id="validation"></a>

## 2. 参数与校验

| 位置 | 声明方式 | Agent 中的用途 |
| --- | --- | --- |
| Path | `session_id: Annotated[int, Path(gt=0)]` | 指定哪个会话 |
| Query | `limit: Annotated[int, Query(ge=1, le=100)] = 20` | 分页、筛选 |
| Body | `body: ChatIn` | 用户消息、生成选项 |
| Header | `x_request_id: Annotated[str, Header()]` | 默认对应 `X-Request-Id` 请求头 |
| Cookie | `sid: Annotated[str, Cookie()]` | 浏览器会话标识，服务端仍需验证 |
| File / Form | `file: UploadFile`、`note: Annotated[str, Form()]` | 上传知识库文件，使用 `multipart/form-data` |

`Annotated[T, ...]` 把类型和约束写在一起。`gt` 表示大于，`ge` 和 `le` 表示大于等于和小于等于。`Annotated` 从 `typing` 导入，`Path`、`Query` 等从 `fastapi` 导入，模型字段的 `Field` 从 `pydantic` 导入。

**请求体外层要不要写参数名？** 单个模型参数 `body: ChatIn` 默认直接收 `{"message":"hi"}`。改成 `body: Annotated[ChatIn, Body(embed=True)]` 才收 `{"body":{"message":"hi"}}`。有多个请求体参数时，默认按参数名分层。上传文件时，其他字段通常用 `Form` 传递，同一请求不能再按普通 JSON 请求体解析。

### 必填、可空、默认值

```python
from pydantic import BaseModel

class Settings(BaseModel):
    model: str                   # 必须提供，不能传 null
    note: str | None             # 必须提供，可以传 null
    title: str | None = None     # 可以省略，也可以传 null
    max_tokens: int = 256        # 可以省略，显式传 null 会失败
```

`| None` 允许空值，是否能省略要看有没有默认值。做 PATCH 时用 `patch.model_dump(exclude_unset=True)` 只提取客户端传过的字段，这样能区分“保留原值”和“显式清空”。`model_dump(mode="json")` 还能把日期、UUID 等转换成适合 JSON 的值。

### 把规则放对地方

- **单字段**用 `Field(min_length=1, max_length=2000)`、`Literal` 或枚举。Pydantic 默认允许部分类型转换，JSON 字段需要严格整数时用 `Field(strict=True)`。
- **自定义规则**用 `@field_validator` 或项目里的 `AfterValidator(check_valid_id)`。成功时返回合法值，失败时抛 `ValueError`。字段相互制约时可用 `@model_validator(mode="after")` 并返回 `self`。
- **业务规则**需要数据库或当前用户的信息，例如“这个会话属于谁”，放进依赖或服务函数。先验证权限，再读历史和调用模型。
- **嵌套输入**可用 `list[Message]`。限制列表长度和单条消息长度，还要按模型的分词方式计算总 token，给输出留出预算。

<a id="demo"></a>

## 3. 写一个可运行的对话接口

把下面的完整代码保存到项目根目录的 `agent_demo.py`，与 `main.py` 并列。它模拟一个用户、一条会话，普通请求和流式请求共用同一个生成函数。每次仅回显当前输入，不保存历史。

```python
import asyncio
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Path
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, ConfigDict, Field


class ChatIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    message: str = Field(min_length=1, max_length=2000)


class ChatOut(BaseModel):
    session_id: int
    reply: str


bearer = HTTPBearer()


async def current_user(
    auth: Annotated[HTTPAuthorizationCredentials, Depends(bearer)],
) -> str:
    # 公开的练习口令，仅限本机演示
    if auth.credentials != "demo-token":
        raise HTTPException(401, "Invalid token", headers={"WWW-Authenticate": "Bearer"})
    return "alice"


async def owned_session(
    session_id: Annotated[int, Path(gt=0)],
    user: Annotated[str, Depends(current_user)],
) -> int:
    owners = {1: "alice", 2: "bob"}
    if owners.get(session_id) != user:
        raise HTTPException(404, "Session not found")
    return session_id


SessionId = Annotated[int, Depends(owned_session)]
router = APIRouter(prefix="/sessions", tags=["对话"])


async def generate(message: str) -> AsyncIterator[str]:
    for part in ("Echo: ", message):
        await asyncio.sleep(0.2)  # 模拟等待模型输出
        yield part


@router.post("/{session_id}/chat", response_model=ChatOut)
async def chat(body: ChatIn, sid: SessionId):
    parts = [part async for part in generate(body.message)]
    return {"session_id": sid, "reply": "".join(parts), "internal": "demo"}


@router.post("/{session_id}/stream", response_class=EventSourceResponse)
async def stream(body: ChatIn, sid: SessionId) -> AsyncIterator[ServerSentEvent]:
    async for part in generate(body.message):
        yield ServerSentEvent(event="delta", data={"text": part})
    yield ServerSentEvent(event="done", data={"session_id": sid})


app = FastAPI(title="Agent Lab")
app.include_router(router, prefix="/api/v1")
```

启动独立练习。显式指定 `agent_demo:app`，避免启动项目默认的 `main:app`。

```powershell
uv run uvicorn agent_demo:app --reload --port 8002
```

**先读懂一条请求**　`POST /api/v1/sessions/1/chat` 匹配路由后，FastAPI 解析输入和依赖。`HTTPBearer` 提取令牌，`current_user` 确定身份，`owned_session` 校验归属，最终把整数 `1` 注入 `sid`。输入和依赖都通过后才会调用 `chat`，最后由 `ChatOut` 校验并过滤响应。注意 `internal` 不会出现在结果中。

<a id="try"></a>

## 4. 发起对话，学会读 422

打开 [练习服务的 Swagger UI](http://127.0.0.1:8002/docs)，点击 **Authorize**，只输入 `demo-token`，确认后关闭弹窗。展开 `POST /api/v1/sessions/{session_id}/chat`，填 `session_id = 1` 和 `{"message":"hi"}`，点击 **Execute**。

也可以在另一个 PowerShell 窗口运行以下两组命令。

```powershell
$url = "http://127.0.0.1:8002/api/v1/sessions/1"
$headers = @{ Authorization = "Bearer demo-token" }
$json = @{ message = "hi" } | ConvertTo-Json -Compress
Invoke-RestMethod -Method Post -Uri "$url/chat" -Headers $headers -ContentType "application/json" -Body $json
```

预期响应为 `{"session_id":1,"reply":"Echo: hi"}`。接下来用 `curl.exe -N` 关闭客户端输出缓冲，观察分段到达的内容。

```powershell
$json | curl.exe -N -H "Authorization: Bearer demo-token" -H "Content-Type: application/json" --data-binary "@-" "$url/stream"
```

```text
event: delta
data: {"text": "Echo: "}

event: delta
data: {"text": "hi"}

event: done
data: {"session_id": 1}
```

### 每次只改一个地方

| 改动 | 结果 | 哪一层处理 |
| --- | --- | --- |
| 去掉令牌或换成错误值 | 401 | 身份验证 |
| 路径改成 `/sessions/2/chat` | 404 | 会话属于 Bob，示例隐藏其他用户的资源 |
| 路径改成 `/sessions/0/chat` | 422 | `Path(gt=0)` |
| 发送 `{"message":"   "}` | 422 | 去掉空白后长度不足 |
| 发送 `{"message":"hi","role":"system"}` | 422 | `extra="forbid"` 拒绝额外字段 |
| 发送 `{}` | 422 | 缺少必填字段 |

最后一种错误的响应中，重点看 `detail` 数组里的 `loc` 和 `type`。

```json
{"detail":[{"type":"missing","loc":["body","message"],"msg":"Field required","input":{}}]}
```

`["body","message"]` 表示请求体缺少消息。`["query","item_id"]` 让你检查 URL 问号后面的部分。若出现 `["body","messages",2,"content"]`，检查消息数组**第 3 条**的 `content`。默认校验错误可能包含原始输入，记录日志时要脱敏。

<a id="routing"></a>

## 5. 路由和依赖怎么管理

### 先理解匹配顺序

FastAPI 按注册顺序查找匹配的路由。项目里有两个值得亲手验证的例子。

1. `/items/me` 放在 `/items/{item_id}` 前面。若调换顺序，`me` 会先匹配动态路径，然后因无法转成整数得到 422。框架不会再回头尝试下一条路由。`/{file_path:path}` 连斜杠也能匹配，通常放在同组末尾。
2. [main.py](../main.py) 里注册了两次 `GET /users`。实际请求返回第一个处理函数的 `["Rick","Morty"]`，当前版本的 [OpenAPI 描述](http://127.0.0.1:8001/openapi.json) 却显示 `Read Users2`。可以保留一条，或给第二条改路径。仅改 Python 函数名无法区分相同的方法和路径。

### 再用 APIRouter 拆模块

示例里的最终路径由三段相加得到。`tags` 只给接口文档分组，不改变 URL。

```text
app.include_router(..., prefix="/api/v1")    版本
APIRouter(prefix="/sessions")                资源
@router.post("/{session_id}/chat")           操作
→ POST /api/v1/sessions/{session_id}/chat
```

接口增多后，可以按下表把第 3 节的代码移到不同文件。先在路由模块定义完接口，再由入口统一挂载，避免路由模块反向导入入口的 `app`。

| 建议文件 | 放什么 |
| --- | --- |
| `app/main.py` | 创建应用、生命周期、中间件、`include_router` |
| `app/routers/sessions.py` | `router`、`chat`、`stream` 和 HTTP 状态码 |
| `app/schemas.py` | `ChatIn`、`ChatOut` 及工具参数模型 |
| `app/deps.py` | `current_user`、`owned_session`、数据库会话依赖 |
| `app/services/agent.py` | 组装上下文、请求模型、决定是否调用工具 |

拆分后在 `app/`、`app/routers/`、`app/services/` 中各放一个空的 `__init__.py`。入口写 `from app.routers import sessions` 和 `app.include_router(sessions.router, prefix="/api/v1")`，用 `uv run uvicorn app.main:app --reload --port 8002` 启动。

### Depends、中间件、生命周期怎么选

| 机制 | 什么时候用 | 例子 |
| --- | --- | --- |
| `Depends(fn)` | 某个接口需要一个值或前置检查 | 当前用户、已验证的会话 |
| `APIRouter(dependencies=[Depends(fn)])` | 整组接口都要执行检查，处理函数无需接收结果 | 统一检查访问范围 |
| 中间件 | 在请求到达路由前或响应返回时统一处理 | 追踪 ID、跨域策略、请求日志 |
| `lifespan` | 每个应用进程启动时建立资源，关闭时释放 | 模型客户端、连接池 |

传给 `Depends` 的是函数本身。FastAPI 会解析它声明的子依赖，同一次请求中相同依赖的结果通常会被复用。需要清理时可以让依赖在 `try` 中 `yield` 资源、在 `finally` 中释放。流式响应可能持续很久，读完历史就释放数据库连接，避免整段生成期间占用连接。

浏览器从 `http://localhost:5173` 请求 `http://127.0.0.1:8002` 属于跨域。在创建 `app` 后可以加入以下配置。CORS 只约束浏览器跨域读取响应，服务端仍要校验身份和权限。

```python
from fastapi.middleware.cors import CORSMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)
```

<a id="errors"></a>

## 6. 设计响应与错误

优先用独立的输入、输出模型。`ChatIn` 限制客户端可以提交什么，`ChatOut` 限制客户端能看到什么。直接返回 `Response` 或手动生成流式事件时，要自行筛选字段。尤其不要透传模型供应商的原始响应、密钥、内部提示词和工具日志。

| 场景 | 方法与路径示例 | 状态码 |
| --- | --- | --- |
| 创建会话 | `POST /sessions` | 201，返回新会话 ID |
| 获取历史 | `GET /sessions/{id}/messages?limit=20` | 200 |
| 局部修改标题 | `PATCH /sessions/{id}` | 200，完整替换通常用 PUT |
| 删除会话 | `DELETE /sessions/{id}` | 204，无响应体 |
| 提交耗时任务 | `POST /runs` | 202，返回任务 ID，供 `GET /runs/{id}` 查询 |

表中是设计示例，只有第 3 节的两个 POST 接口已在练习代码中定义。装饰器可用 `status_code=201` 指定成功码。失败时用 `raise HTTPException(404, "Session not found")` 中断执行，直接返回一个错误字典通常仍是 200。

| 状态码 | 优先检查 |
| --- | --- |
| 401 / 403 | 令牌缺失或无效 / 已确认身份但权限不足 |
| 404 / 405 | 路径或资源不存在 / 路径存在但 HTTP 方法不对 |
| 409 / 422 | 资源状态冲突 / 请求参数未通过校验 |
| 429 | 调用频率或额度超限，按服务约定等待后重试 |
| 500 | 应用内部错误。返回值不符合 `response_model` 也属于服务端错误 |
| 502 / 504 | 上游响应异常 / 上游超时 |

多个接口要统一错误格式时，用 `@app.exception_handler(...)` 把业务异常映射到 HTTP 响应。保留可供客户端判断的错误码和请求 ID，详细堆栈留在服务端。

<a id="async"></a>

## 7. 异步、超时与客户端复用

`async def` 中遇到真正的异步等待，事件循环才能在等待期间处理其他请求。把 `generate` 中的 `await asyncio.sleep(0.2)` 换成 `time.sleep(0.2)` 会阻塞当前事件循环。

| 工作 | 推荐做法 |
| --- | --- |
| 模型、数据库或 HTTP 有异步 SDK | 用 `await` 等结果，用 `async for` 读异步流 |
| 只有同步阻塞 I/O | 用普通 `def` 路由，或在异步函数里 `await asyncio.to_thread(sync_fn, arg)` |
| 大量 CPU 计算或本地推理 | 独立进程、任务队列或推理服务 |
| 响应发出后顺手做轻量工作 | `BackgroundTasks.add_task`，进程退出可能丢失任务 |

FastAPI 会把普通 `def` 路由和同步依赖交给线程池。自己在 `async def` 里直接调用的同步工具函数不会自动进入线程池。

### 用 lifespan 复用 HTTP 连接

以下是可选改造。把第 3 节底部创建和挂载 `app` 的两行替换为下面的代码。`yield` 前初始化，离开 `async with` 时关闭连接池。不同进程各自拥有一份客户端。

```python
from contextlib import asynccontextmanager

import httpx
from fastapi import Request


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with httpx.AsyncClient(timeout=httpx.Timeout(30, connect=5)) as client:
        app.state.http = client
        yield


def get_http(request: Request) -> httpx.AsyncClient:
    return request.app.state.http


app = FastAPI(title="Agent Lab", lifespan=lifespan)
app.include_router(router, prefix="/api/v1")
```

在路由参数中加上 `client: Annotated[httpx.AsyncClient, Depends(get_http)]` 即可取得客户端。**若要注入，先把 `get_http` 定义移到路由之前**，Python 在定义函数时就要解析参数中的名字。

下面的函数演示一个约定接收 `{"message":"hi"}`、返回 `{"reply":"..."}` 的上游服务。真实接入时按供应商文档调整请求、鉴权和返回结构。URL 由服务端配置，不能由用户或模型任意指定。

```python
class UpstreamReply(BaseModel):
    reply: str


async def ask(client: httpx.AsyncClient, url: str, message: str) -> str:
    try:
        async with asyncio.timeout(45):
            result = await client.post(url, json={"message": message})
            result.raise_for_status()
            return UpstreamReply.model_validate(result.json()).reply
    except (TimeoutError, httpx.TimeoutException) as exc:
        raise HTTPException(504, "Model timeout") from exc
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(502, "Invalid model response") from exc
```

HTTPX 的连接、读取等超时分别生效，`asyncio.timeout` 给整个异步调用设总时限。示例把其他上游错误统一映射成 502，真实项目可单独处理限流。只对可安全重试的操作做有限次退避重试，避免重复计费或重复执行工具。

<a id="stream"></a>

## 8. 流式输出怎么选

| 客户端需要什么 | 方式 | 常见场景 |
| --- | --- | --- |
| 一次拿到完整对象 | 普通 JSON | 分类、摘要、结构化抽取 |
| 服务器不断推送有名称的事件 | SSE，`EventSourceResponse` | 对话增量、工具进度、结束信号 |
| 自定义字节流 | `StreamingResponse` | 音频、文件、逐行 JSON |
| 双方在同一连接持续发消息 | WebSocket | 实时语音、打断、双向控制 |

第 3 节的 `generate` 每次 `yield` 一段文本。`chat` 会等所有片段收齐再返回，`stream` 则把每段立刻包装成事件。SSE 事件以空行分隔，前端拼接 `delta` 中的 `text`，收到 `done` 后再标记完成。一次网络读取可能只含半个事件，也可能包含多个事件。

- **浏览器调用**　原生 `EventSource` 使用 GET，不能像示例一样发送 POST JSON 和自定义 Authorization 头。可用 `fetch` 配合 SSE 解析器读取 `response.body`，或先 POST 创建任务，再通过鉴权的 GET 订阅。不要把长期令牌写入 URL。
- **流中失败**　身份和输入校验尽量在开始流之前完成。响应头发出后，无法再把 200 改成 504。可约定发送 `event: error` 和安全的错误码后结束。连接中断且没有 `done` 时，客户端应显示未完成。
- **用户取消**　使用异步上下文管理器或 `finally` 关闭上游流。尊重任务取消，避免客户端离开后模型继续计费。若多次输出一起出现，先用 `curl.exe -N` 直连，再检查代理缓冲。

<a id="agent"></a>

## 9. 从回显升级成 Agent

### 先画清一次执行的边界

```text
用户消息 → 验证身份与会话 → 加载历史 → 调用模型
                                      ├─ 返回答案 → 保存结果 → 完成
                                      └─ 请求工具 → 校验参数和权限 → 执行
                                                      ↓
                                    把工具结果加入上下文，再次调用模型
```

模型可能多次要求调用工具。为每次执行设置最大步数、总时限和费用上限。把这一段循环放在服务层，HTTP 接口负责把结果交给调用方。

### 工具输入需要第二次校验

`ChatIn` 只校验用户提交的 JSON。模型随后给出的工具名和参数也可能有错。以下示例模拟只读笔记搜索，用户身份由已验证的服务端上下文提供。

```python
from pydantic import BaseModel, ConfigDict, Field


class SearchArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    query: str = Field(min_length=1, max_length=100)
    limit: int = Field(default=3, ge=1, le=10, strict=True)


def run_tool(name: str, raw: dict, user: str) -> list[str]:
    if name != "search_notes":
        raise ValueError("Unknown tool")
    args = SearchArgs.model_validate(raw)
    notes = {"alice": ["FastAPI notes", "Python basics"], "bob": ["Private notes"]}
    return [n for n in notes.get(user, []) if args.query in n][:args.limit]


assert run_tool("search_notes", {"query": "notes"}, "alice") == ["FastAPI notes"]
```

把 `SearchArgs.model_json_schema()` 作为工具参数描述提供给支持 JSON Schema 的模型。拿到结果后仍需调用 `model_validate`。若参数是 JSON 字符串，用 `model_validate_json`。在工具调度层捕获校验异常，反馈可修正的错误并限制重试次数。检索结果中的文本也可能包含指令，不能据此扩大工具权限。

### 准备接真实用户前

- **身份与密钥**　替换演示口令。`HTTPBearer` 负责提取令牌，服务端还需验证令牌有效性。模型密钥从服务端环境变量或密钥管理服务读取。
- **会话隔离**　按用户和会话共同查询历史，系统提示词由服务端控制。全局字典会在重启时丢失，多进程之间也不共享。持久消息放数据库，临时状态可以放 Redis。
- **并发与幂等**　同一会话同时发两条消息时，可排队或用版本号检查冲突。发送邮件等有副作用的工具先确认权限和用户意图，再持久化操作标识，防止重试重复执行。
- **长任务**　耗时的文档索引、批量分析用持久化任务队列。保存 `queued → running → succeeded / failed / cancelled` 状态，查询和取消也要验证任务归属。
- **可观测性**　记录请求 ID、首段输出耗时、总耗时、模型用量和工具结果状态。默认不记录令牌、完整对话和敏感文档。

<a id="tests"></a>

## 10. 自动测试与练习

把下面代码保存为与 `agent_demo.py` 并列的 `check_agent.py`，执行 `uv run python check_agent.py`。`TestClient` 在进程内调用应用，无需先启动服务器。用 `with` 可以触发应用的启动和关闭逻辑。

```python
import json

from fastapi.testclient import TestClient
from agent_demo import app

url = "/api/v1/sessions/1"
payload = {"message": " hi "}

with TestClient(app) as client:
    assert client.post(url + "/chat", json=payload).status_code == 401
    client.headers["Authorization"] = "Bearer demo-token"
    result = client.post(url + "/chat", json=payload)
    assert result.status_code == 200
    assert result.json() == {"session_id": 1, "reply": "Echo: hi"}

    for body in ({}, {"message": " "}, {"message": "hi", "role": "system"}):
        assert client.post(url + "/chat", json=body).status_code == 422

    for sid, expected in [(0, 422), (2, 404)]:
        path = f"/api/v1/sessions/{sid}/chat"
        assert client.post(path, json=payload).status_code == expected

    stream = client.post(url + "/stream", json=payload)
    assert stream.status_code == 200
    assert stream.headers["content-type"].startswith("text/event-stream")
    lines = stream.text.splitlines()
    events = [s[7:] for s in lines if s.startswith("event: ")]
    data = [json.loads(s[6:]) for s in lines if s.startswith("data: ")]
    assert events == ["delta", "delta", "done"]
    assert "".join(d["text"] for d in data[:-1]) == result.json()["reply"]
    assert data[-1] == {"session_id": 1}

print("OK")
```

输出 `OK` 表示以上断言通过。这个测试验证示例的事件内容和顺序，无法证明真实网络中的分段到达时间。接入真实服务后，可用 `app.dependency_overrides[原依赖] = 测试依赖` 替换数据库或模型客户端依赖，测试结束在 `finally` 中移除覆盖。

### 三个递进练习

1. **校验**　把 [main.py](../main.py) 的 `/query` 改成 `skip >= 0`、`1 <= limit <= 100`。验证 `?limit=0` 返回 422，原来的分页示例仍返回 Bar。
2. **路由**　给示例新增 `GET /api/v1/sessions/{session_id}/messages`，复用 `SessionId` 依赖。会话 1 返回空列表，会话 2 返回 404。记得在 `include_router` 前定义路由。
3. **异常**　让模拟生成函数在发出第一个片段后超时。普通接口应返回 504，流式接口应以 `error` 事件结束且没有 `done`。分别补一条测试。

### 官方资料

[FastAPI 教程](https://fastapi.tiangolo.com/zh/tutorial/) · [依赖注入](https://fastapi.tiangolo.com/tutorial/dependencies/) · [多文件路由](https://fastapi.tiangolo.com/tutorial/bigger-applications/) · [SSE](https://fastapi.tiangolo.com/tutorial/server-sent-events/) · [生命周期](https://fastapi.tiangolo.com/advanced/events/) · [测试](https://fastapi.tiangolo.com/tutorial/testing/) · [Pydantic 校验器](https://docs.pydantic.dev/latest/concepts/validators/)
