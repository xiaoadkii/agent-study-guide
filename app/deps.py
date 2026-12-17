from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from typing import Annotated
from fastapi import Depends, HTTPException, Path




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
    # dict.get(key) 在键不存在时返回 None，不会像 owners[key] 那样抛 KeyError。
    if owners.get(session_id) != user:
        # 会话不存在和会话不属于当前用户都返回 404，避免泄露其他用户的会话信息。
        raise HTTPException(404, "Session not found")

    return session_id


# 为一段较长的类型声明创建别名，后面的接口可以直接写 sid: SessionId。
# 它实际表示：sid 是 int，并且其值来自 owned_session() 的执行结果。
SessionId = Annotated[int, Depends(owned_session)]