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