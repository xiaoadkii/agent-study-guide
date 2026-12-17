"""一个用于学习 FastAPI 请求处理流程的简化版 Agent 接口。

这个示例并没有调用真正的大模型：``generate()`` 只是把用户输入原样返回，
并通过短暂休眠模拟模型逐段生成内容的过程。

请求的大致处理顺序是：

1. FastAPI 从请求中解析路径参数、请求体和 Authorization 请求头；
2. 依次执行 ``current_user()``、``owned_session()`` 两个依赖函数；
3. 只有身份和会话归属校验都通过后，才会执行 chat 或 stream；
4. chat 一次性返回完整 JSON，stream 使用 SSE 逐段返回内容。

当前 pyproject.toml 配置的入口是 ``main:app``。如果想单独运行本文件，可执行：
``uv run fastapi dev --entrypoint agent_demo:app``。
"""

# asyncio 是 Python 标准库中的异步 I/O 框架。
# 这里使用它的 sleep() 模拟“等待模型返回结果”，等待期间不会阻塞事件循环。
import asyncio

# AsyncIterato r[str] 是类型标注，表示“可以异步地逐个产出字符串的迭代器”。
from collections.abc import AsyncIterator

# Annotated 可以给一个普通类型附加额外信息。
# FastAPI 会读取这些额外信息，用它完成参数校验和依赖注入。
from typing import Annotated

# APIRouter：把一组相关接口组织到一起。
# Depends：声明当前参数依赖另一个函数的返回值。
# HTTPException：主动终止请求并返回指定的 HTTP 错误。
# Path：描述和校验 URL 路径参数。
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Path

# HTTPBearer 负责读取形如“Authorization: Bearer demo-token”的请求头。
# HTTPAuthorizationCredentials 是解析后的认证信息类型。
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

# SSE（Server-Sent Events）允许服务器在同一个 HTTP 连接中持续向客户端推送事件。
from fastapi.sse import EventSourceResponse, ServerSentEvent

# Pydantic 模型负责请求数据校验、类型转换，以及响应数据序列化。
from pydantic import BaseModel, ConfigDict, Field


# ChatIn 描述聊天接口接收的 JSON 请求体。
# 继承 BaseModel 后，FastAPI 会自动把请求 JSON 转换成 ChatIn 对象。
class ChatIn(BaseModel):
    # extra="forbid"：请求体出现 message 以外的字段时直接报错。
    # str_strip_whitespace=True：自动移除所有字符串首尾的空白字符。
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    # message: str 是类型标注；Field(...) 进一步限制字符串长度为 1～2000。
    # 如果校验失败，FastAPI 会自动返回 422，不会进入下面的接口函数。
    message: str = Field(min_length=1, max_length=2000)


# ChatOut 描述非流式聊天接口最终对外返回的 JSON 结构。
class ChatOut(BaseModel):
    session_id: int
    reply: str


# 创建 Bearer Token 认证规则。这里只是创建规则，真正使用发生在 Depends(bearer)。
bearer = HTTPBearer()


async def current_user(
    # Annotated 的基础类型是 HTTPAuthorizationCredentials；
    # Depends(bearer) 告诉 FastAPI：先执行 bearer，再把结果传给 auth。
    auth: Annotated[HTTPAuthorizationCredentials, Depends(bearer)],
) -> str:
    """校验访问令牌，并返回当前用户名。

    这是一个 FastAPI 依赖函数，不需要我们手动调用。接口需要当前用户时，
    FastAPI 会根据 Depends 自动执行它。
    """

    # credentials 是去掉“Bearer ”前缀后的令牌内容。
    # 这是公开的练习口令，仅限本机演示；真实项目不能把令牌直接写在源码中。
    if auth.credentials != "demo-token":
        # raise 会立即结束当前请求。
        # 401 表示未通过身份认证；WWW-Authenticate 告诉客户端使用 Bearer 认证。
        raise HTTPException(401, "Invalid token", headers={"WWW-Authenticate": "Bearer"})

    # 真实项目通常会根据令牌查询用户；这里固定返回 alice 以简化示例。
    return "alice"


async def owned_session(
    # session_id 来自 URL 中的 {session_id}。
    # Path(gt=0) 要求它必须是一个大于 0 的整数。
    session_id: Annotated[int, Path(gt=0)],

    # FastAPI 会先执行 current_user()，再把它的返回值赋给 user。
    # 因此，执行到本函数时，身份认证已经通过。
    user: Annotated[str, Depends(current_user)],
) -> int:
    """确认当前用户是否拥有指定会话，并返回合法的会话 ID。"""

    # 用字典临时模拟数据库中的会话归属关系：键是会话 ID，值是用户名。
    owners = {1: "alice", 2: "bob"}
    print(session_id)
    # dict.get(key) 在键不存在时返回 None，不会像 owners[key] 那样抛 KeyError。
    if owners.get(session_id) != user:
        # 会话不存在和会话不属于当前用户都返回 404，避免泄露其他用户的会话信息。
        raise HTTPException(404, "Session not found")

    return session_id


# 为一段较长的类型声明创建别名，后面的接口可以直接写 sid: SessionId。
# 它实际表示：sid 是 int，并且其值来自 owned_session() 的执行结果。
SessionId = Annotated[int, Depends(owned_session)]

# 路由器内所有接口都会带上 /sessions 前缀。
# tags 只用于 OpenAPI/Swagger 文档中的接口分组。
router = APIRouter(prefix="/sessions", tags=["对话"])


async def generate(message: str) -> AsyncIterator[str]:
    """模拟模型生成内容，并异步地逐段产出字符串。

    函数中同时出现 ``async def`` 和 ``yield``，因此它是“异步生成器”。
    调用 generate() 得到的不是最终字符串，需要使用 ``async for`` 逐段读取。
    """

    # 元组 ("Echo: ", message) 中有两个元素，循环会依次处理它们。
    for part in ("Echo: ", message):
        # await 表示暂停当前协程 0.2 秒。
        # 暂停期间，事件循环可以继续处理其他请求，而不是让当前线程傻等。
        await asyncio.sleep(0.2)

        # yield 每次只产出一个片段，并保留函数当前执行位置，供下次迭代继续。
        yield part


# 最终完整路径是 /api/v1/sessions/{session_id}/chat：
# /api/v1 来自文件末尾 include_router()，/sessions 来自 APIRouter。
# response_model=ChatOut 会校验并过滤接口最终返回的数据。
@router.post("/{session_id}/chat", response_model=ChatOut)
async def chat(body: ChatIn, sid: SessionId):
    """收集所有生成片段，然后一次性返回完整回复。"""

    # 这是异步列表推导式，等价于：
    # parts = []
    # async for part in generate(body.message):
    #     parts.append(part)
    #
    # 它会等 generate() 全部完成后才继续，所以该接口并不向客户端流式返回。
    parts = [part async for part in generate(body.message)]

    # "".join(parts) 使用空字符串把所有片段连接起来。
    # internal 不在 ChatOut 中，因此 response_model 会把它从最终响应中移除。
    return {"session_id": sid, "reply": "".join(parts), "internal": "demo"}


# response_class 指定这个接口返回 SSE 事件流，而不是普通的一次性 JSON 响应。
@router.post("/{session_id}/stream", response_class=EventSourceResponse)
async def stream(body: ChatIn, sid: SessionId) -> AsyncIterator[ServerSentEvent]:
    """把模型生成的每个片段立即作为一个 SSE 事件发送给客户端。"""

    # async for 每拿到一个新片段就进入一次循环，无须等待全部片段生成完。
    async for part in generate(body.message):
        # event="delta" 是事件名称；data 是发送给客户端的事件数据。
        yield ServerSentEvent(event="delta", data={"text": part})

    # 所有文本发送完后，再发送一个 done 事件通知客户端流已经结束。
    yield ServerSentEvent(event="done", data={"session_id": sid})


# 创建 FastAPI 应用对象。title 会显示在自动生成的 API 文档中。
app = FastAPI(title="Agent Lab")

# 把 router 注册到应用，并额外增加 /api/v1 前缀。
# 因此本文件最终提供两个接口：
# POST /api/v1/sessions/{session_id}/chat
# POST /api/v1/sessions/{session_id}/stream
app.include_router(router, prefix="/api/v1")
