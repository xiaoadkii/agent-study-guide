from fastapi import APIRouter
from fastapi.sse import EventSourceResponse, ServerSentEvent
# AsyncIterato r[str] 是类型标注，表示“可以异步地逐个产出字符串的迭代器”。
from collections.abc import AsyncIterator

from app.deps import SessionId
from app.services.agent import generate
from app.schemas import ChatIn, ChatOut


router = APIRouter(prefix="/sessions", tags=["对话"])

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