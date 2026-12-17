# FastAPI 项目分层规范与实践

本文面向从 Java 转向 Python/FastAPI 的开发者，目标不是照搬一套固定目录，而是建立判断代码边界的方法。示例以当前 Agent 学习项目为背景，可与 [FastAPI 快速上手](./fastapi-quickstart.md) 配合阅读。

## 1. 先记住三个原则

### 1.1 分层的核心是依赖关系，不是目录数量

创建 `routers/`、`services/`、`repositories/` 并不代表项目已经完成分层。真正需要控制的是代码依赖方向：

```text
Router / API
    ↓
Service / Use Case
    ↓
Repository / Model Client / Tool
    ↓
Database / 外部模型 / 第三方服务
```

箭头表示“上层可以调用下层”。下层不应反向导入上层，例如：

```text
services/agent.py
    × 不应 import app.main
    × 不应 import app.routers.sessions
    × 尽量不直接依赖 HTTPException
```

否则容易产生循环导入，也会让业务逻辑只能在 FastAPI 请求中使用。

### 1.2 把因同一个原因变化的代码放在一起

可以用“变化原因”检验边界：

- 修改 HTTP 路径，主要影响 Router；
- 修改请求字段，主要影响 Schema；
- 更换模型供应商，主要影响 Model Client；
- 把内存存储换成 PostgreSQL，主要影响 Repository；
- 修改 Agent 工具循环规则，主要影响 Orchestrator/Service。

如果更换模型供应商需要同时修改 Router、数据库、鉴权和工具代码，说明边界没有划清。

### 1.3 从简单结构开始，出现真实需求后再拆

不要为了“像企业项目”提前创建大量空目录、抽象类和 `Impl`。过度分层会增加跳转成本，却没有隔离任何变化。

Python 项目尤其不要机械照搬 Java 中常见的：

```text
AgentService
AgentServiceImpl
AbstractAgentService
DefaultAgentServiceImpl
AgentServiceFactory
```

只有存在多个实现、测试替换或运行时选择等真实需求时，才值得引入接口抽象。

## 2. 常见层的职责边界

| 层 | 主要职责 | 不应该承担的职责 |
| --- | --- | --- |
| `main` | 创建应用、注册中间件、管理生命周期、挂载路由 | 具体业务规则、SQL、模型调用 |
| Router/API | 解析 HTTP 输入、声明状态码、调用 Service、构造响应 | 复杂流程、直接写 SQL、供应商协议处理 |
| Schema | 请求和响应校验、序列化、OpenAPI 描述 | 数据库访问、外部请求、业务流程 |
| Dependency | 当前用户、数据库会话、权限前置检查、请求级对象 | 完整业务用例、复杂 Agent 循环 |
| Service/Use Case | 执行业务用例、编排多个下层能力 | FastAPI 路由注册、直接读取 Request |
| Repository | 数据查询与持久化、屏蔽存储细节 | HTTP 状态码、模型调用决策 |
| Client/Infrastructure | 调用模型、Redis、对象存储和第三方 API | 决定业务权限和业务流程 |
| Domain（按需） | 核心业务对象和不依赖框架的规则 | HTTP、数据库驱动、供应商 SDK |

这些层不要求每个项目全部具备。没有数据库时，不需要为了完整而创建空的 `repositories/`。

## 3. 推荐的依赖方向

### 3.1 Router 应该保持轻薄

Router 通常只做四件事：

1. 声明并接收输入；
2. 获取依赖；
3. 调用业务用例；
4. 把结果转换为 HTTP 响应。

```python
@router.post("/{session_id}/chat", response_model=ChatOut)
async def chat(
    body: ChatIn,
    session_id: SessionId,
    service: ChatServiceDep,
) -> ChatOut:
    reply = await service.chat(session_id, body.message)
    return ChatOut(session_id=session_id, reply=reply)
```

出现下列内容时，通常应该把逻辑移到 Service：

- 大量业务 `if/else`；
- 查询和更新数据库；
- 加载历史并拼装模型上下文；
- 模型重试、超时和降级；
- Agent 工具调用循环；
- 事务提交与回滚。

简单的参数转换和响应构造不必为了追求“薄”而再包装一层。

### 3.2 Service 表达一个完整业务用例

Service 的方法应描述业务动作，而不是暴露底层技术步骤：

```python
class ChatService:
    def __init__(self, sessions: SessionRepository, model: ModelClient):
        self.sessions = sessions
        self.model = model

    async def chat(self, user_id: str, session_id: int, message: str) -> str:
        session = await self.sessions.get_owned(user_id, session_id)
        history = await self.sessions.list_messages(session.id)
        reply = await self.model.generate(history, message)
        await self.sessions.append_exchange(session.id, message, reply)
        return reply
```

Service 应尽量能够脱离 FastAPI 被以下入口复用：

- 自动测试；
- 命令行脚本；
- 后台任务；
- 消息队列消费者；
- 另一个 API 协议。

### 3.3 Repository 屏蔽存储细节

Router 或 Service 不应该到处散落 SQL。Repository 提供业务需要的数据能力：

```python
class SessionRepository:
    async def get_owned(self, user_id: str, session_id: int) -> Session:
        ...

    async def list_messages(self, session_id: int) -> list[Message]:
        ...

    async def append_exchange(
        self,
        session_id: int,
        user_message: str,
        assistant_message: str,
    ) -> None:
        ...
```

是否每张表都需要一个 Repository，要看业务复杂度。简单 CRUD 可以直接在较小的 Service 中使用数据库会话；当查询开始复用、存储实现可能变化或测试需要替换时，再提取 Repository。

### 3.4 Client 隔离第三方协议

模型 SDK、支付 SDK、HTTP API 的请求和返回格式不应渗透到业务代码中：

```python
from typing import Protocol


class ModelClient(Protocol):
    async def generate(self, messages: list[dict[str, str]]) -> str:
        ...
```

不同供应商分别实现这个能力：

```text
OpenAIModelClient
LocalModelClient
FakeModelClient（测试）
```

只有确实需要多个实现或测试替换时，再引入 `Protocol`。不要为唯一实现提前制造接口和工厂。

## 4. 数据模型不要长期混用

小型练习中，一个 Pydantic 模型可能暂时承担多种角色；项目扩大后应区分：

| 类型 | 示例 | 用途 |
| --- | --- | --- |
| API 输入模型 | `ChatIn` | 限制客户端能提交什么 |
| API 输出模型 | `ChatOut` | 限制客户端能看到什么 |
| ORM 模型 | `SessionTable` | 映射数据库表 |
| 领域对象 | `Session`、`Message` | 表达业务语义和规则 |
| 第三方响应模型 | `ProviderResponse` | 校验模型供应商返回值 |

不要直接把 ORM 对象或模型供应商的原始响应返回给客户端，否则容易：

- 暴露内部字段、密钥、提示词或调试信息；
- 让 API 与数据库字段强耦合；
- 触发 ORM 懒加载问题；
- 让第三方协议变化直接破坏自己的 API。

## 5. 依赖注入应该注入“资源或能力”

适合通过 `Depends` 提供的内容包括：

- 当前用户；
- 已验证的会话；
- 数据库 Session；
- Service；
- Repository；
- 模型 Client；
- 请求级配置或追踪信息。

`Depends` 的价值是管理前置检查、请求级资源、生命周期和可替换实现，不是把所有普通函数都包装成依赖。

依赖函数之间可以形成清晰的校验链：

```text
HTTPBearer
    ↓
current_user
    ↓
owned_session
    ↓
路由处理函数
```

同一次请求中重复使用相同依赖时，FastAPI 通常会复用结果。

## 6. 生命周期和资源复用

数据库连接池、`httpx.AsyncClient`、模型 Client 等资源不应在每次请求中重新创建。应在应用启动时创建，在关闭时释放：

```python
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with httpx.AsyncClient() as client:
        app.state.http = client
        yield


app = FastAPI(lifespan=lifespan)
```

需要特别注意：

- 多进程部署时，每个进程都有自己的连接池和 Client；
- 流式响应可能持续很久，不要无意义地全程占用数据库连接；
- 应用关闭和任务取消时要正确释放上游流和连接；
- 不要把包含请求状态的可变对象做成无保护的全局单例。

## 7. 异步边界必须真实

把函数写成 `async def` 不会自动让同步代码变成异步。需要逐项确认：

- 数据库驱动是否支持异步；
- 模型 SDK 是否提供异步接口；
- HTTP Client 是否异步；
- 是否在事件循环中调用了 `requests`、`time.sleep`；
- 是否把 CPU 密集任务错误地放进异步函数。

推荐方式：

| 工作类型 | 处理方式 |
| --- | --- |
| 异步数据库、HTTP、模型 SDK | `async def` + `await` |
| 只有同步阻塞 I/O | 普通 `def` 路由，或显式转移到线程池 |
| 图片处理、本地推理等 CPU 密集任务 | 多进程、任务队列或独立服务 |
| 多个互不依赖的异步调用 | 使用结构化并发并设置取消与超时 |

异步 Service 的每个耗时步骤也必须是真异步：

```python
async def chat(...):
    history = await repository.list_messages(...)
    reply = await model_client.generate(history)
    await repository.save_message(reply)
    return reply
```

## 8. 业务异常与 HTTP 异常分开

练习代码中直接抛 `HTTPException` 很方便，但业务扩大后，Service 最好抛业务异常：

```python
class SessionNotFoundError(Exception):
    pass
```

```python
class ChatService:
    async def chat(...):
        session = await self.repository.find(...)
        if session is None:
            raise SessionNotFoundError()
```

然后在 API 边界统一转换：

```python
@app.exception_handler(SessionNotFoundError)
async def handle_session_not_found(request, exc):
    return JSONResponse(status_code=404, content={"detail": "Session not found"})
```

这样 Service 不依赖 HTTP，将来可以被后台任务和命令行复用。

异常返回还应满足：

- 客户端能通过稳定错误码判断类型；
- 不向客户端返回堆栈和内部提示词；
- 服务端日志包含请求 ID；
- 身份、令牌和对话内容按敏感数据处理。

## 9. 事务边界放在哪里

事务通常应该覆盖一个完整业务用例，而不是由 Router 零散提交：

```text
接收消息
→ 校验会话版本
→ 保存用户消息
→ 保存执行状态
→ 提交事务
```

需要避免：

- Repository 每执行一条 SQL 就自行提交，导致业务用例无法整体回滚；
- 在长时间模型生成期间一直持有数据库事务和连接；
- 流式响应已经发出后才发现关键数据无法提交；
- 重试导致消息、扣费或工具副作用重复执行。

对于长时间 Agent 执行，可以先用短事务保存 `queued/running` 状态，生成完成后再用另一个短事务保存结果。

## 10. Agent 项目特有的分层

普通的 Controller-Service-Repository 不足以描述 Agent 的执行过程。建议明确下面的边界：

```text
HTTP Router
    ↓
Agent Orchestrator
    ├─ 加载会话和历史
    ├─ 组装上下文
    ├─ 调用模型
    ├─ 判断并执行工具
    ├─ 限制步数、时限和费用
    └─ 保存执行结果
          ↓
Model Client / Tool Registry / Repository
```

### 10.1 Orchestrator 管理执行循环

Orchestrator 应负责：

- 最大工具调用步数；
- 总超时和取消；
- token/费用预算；
- 模型响应与工具结果的衔接；
- 运行状态转换；
- 最终结果和失败原因。

不要把所有逻辑都塞进一个几百行的 `generate()`。

### 10.2 工具层需要二次校验

用户请求通过 `ChatIn` 校验，不代表模型生成的工具参数可信。工具调用必须再次校验：

- 工具名是否在白名单；
- 参数是否满足 Schema；
- 当前用户是否具有权限；
- 目标资源是否属于当前用户；
- 是否存在副作用；
- 是否需要用户确认；
- 重试是否会重复执行。

模型不能决定自己的权限，也不能通过提示词扩大工具能力。

### 10.3 流式事件应该有稳定协议

不要只向客户端裸发字符串。可以定义明确事件：

```text
run.started
message.delta
tool.started
tool.completed
run.completed
run.failed
```

每个事件至少考虑：

- `run_id`；
- 事件类型；
- 序号；
- 可安全展示的数据；
- 错误码；
- 是否为最终事件。

响应头发出后通常无法再把 HTTP 200 改成 500，因此流内错误必须通过约定的错误事件表达。

### 10.4 Prompt 也需要版本管理

系统提示词不是散落在代码中的普通长字符串。真实项目应考虑：

- 提示词模板和版本；
- 使用的模型和参数；
- 工具定义版本；
- 变更记录与回滚；
- 敏感内容和日志脱敏；
- 针对版本的评测结果。

## 11. 推荐的项目演进路径

### 阶段一：学习和原型

```text
app/
├── __init__.py
├── main.py
├── deps.py
├── schemas.py
├── routers/
│   ├── __init__.py
│   └── sessions.py
└── services/
    ├── __init__.py
    └── agent.py
```

当前项目处于这个阶段。这套结构已经足够，不要急着增加十几个目录。

### 阶段二：数据库和真实模型接入

```text
app/
├── main.py
├── core/
│   ├── config.py
│   └── exceptions.py
├── routers/
├── schemas/
├── services/
│   └── chat.py
├── repositories/
│   └── sessions.py
└── clients/
    └── model.py
```

出现这些需求时再扩展：

| 需求 | 建议增加的边界 |
| --- | --- |
| 数据库持久化 | `repositories/`、数据库模型和迁移 |
| 接入真实模型 | `clients/model.py` |
| 环境变量增多 | `core/config.py` |
| 统一业务错误 | `core/exceptions.py` |
| 多个 Agent 工具 | `tools/` 和工具注册表 |
| Agent 循环复杂 | `services/orchestrator.py` |
| 后台长任务 | 独立 Worker 和持久化任务状态 |

### 阶段三：按业务功能组织

当全局 `routers/`、`schemas/`、`services/` 中的文件越来越多时，可以改为按功能聚合：

```text
app/
├── main.py
├── core/
├── features/
│   ├── sessions/
│   │   ├── router.py
│   │   ├── schemas.py
│   │   ├── service.py
│   │   └── repository.py
│   └── agent_runs/
│       ├── router.py
│       ├── schemas.py
│       ├── orchestrator.py
│       └── events.py
└── infrastructure/
    ├── db/
    └── model_clients/
```

这种“按功能优先、内部再分层”的结构，通常比一个巨大的全局 `services/` 更容易维护。项目规模尚小时不要提前迁移。

## 12. 常见反模式

### 12.1 万能 Service

```text
AgentService
├─ 认证
├─ 数据库
├─ Prompt
├─ 模型调用
├─ 工具执行
├─ SSE 格式
└─ 日志
```

类名虽然叫 Service，本质仍是未分层的单体函数集合。

### 12.2 Router 直接访问一切

Router 同时调用数据库、模型 SDK 和 Redis，会导致接口无法单测，协议与业务逻辑紧密耦合。

### 12.3 每个函数都包一层

没有复用、替换或隔离需求时，`router → service → manager → handler → helper` 只是增加跳转。

### 12.4 循环导入

常见错误：

```text
main → router → service → main
```

解决方法不是在函数内部偷偷延迟 import，而是重新调整依赖方向和共享对象的位置。

### 12.5 用全局字典保存正式状态

全局字典在重启后丢失，多进程之间也不共享。它只适合练习和测试，不适合真实会话和任务状态。

### 12.6 仅导入中间件却没有注册

```python
from fastapi.middleware.cors import CORSMiddleware
```

这不会启用 CORS。还必须调用 `app.add_middleware(...)`。如果不需要，就删除无用导入。

## 13. 测试应该沿边界展开

| 测试类型 | 验证内容 | 是否需要真实外部服务 |
| --- | --- | --- |
| Schema 单元测试 | 字段校验、默认值、非法输入 | 否 |
| Service 单元测试 | 业务分支、权限、Agent 步数限制 | 否，使用 Fake Repository/Client |
| Repository 集成测试 | SQL、事务、数据库约束 | 通常需要测试数据库 |
| Router/API 测试 | 路径、状态码、依赖和响应结构 | 不需要启动真实端口 |
| 端到端测试 | 完整部署链路 | 按环境决定 |

好的分层会让大部分业务测试不需要启动 FastAPI，也不需要调用真实模型。

## 14. 代码审查清单

提交分层改造前，可以逐项检查：

### 结构与导入

- [ ] 包目录是否正确使用 `__init__.py`；
- [ ] 从项目根目录启动时，导入路径是否仍然有效；
- [ ] `pyproject.toml` 的 FastAPI 入口是否指向实际应用；
- [ ] 是否存在下层反向导入 Router 或 `main`；
- [ ] 是否出现循环导入；
- [ ] 是否残留重复实现和无用 import。

### HTTP 边界

- [ ] Router 是否主要负责 HTTP 输入输出；
- [ ] 输入和输出是否使用独立 Schema；
- [ ] HTTP 状态码和错误格式是否一致；
- [ ] 权限检查是否发生在读取资源之前；
- [ ] 流式响应是否定义完成、失败和取消语义。

### Service 与数据

- [ ] Service 是否表达完整业务用例；
- [ ] 事务是否覆盖正确的业务边界；
- [ ] 数据库连接是否在长任务前及时释放；
- [ ] ORM 模型是否直接泄露到 API；
- [ ] 重试是否可能产生重复副作用。

### 异步与资源

- [ ] `async def` 中是否存在阻塞 I/O；
- [ ] HTTP/数据库/模型 Client 是否被复用；
- [ ] 是否设置总超时、取消和资源清理；
- [ ] CPU 密集任务是否被移出事件循环；
- [ ] 多进程下是否错误依赖进程内全局状态。

### Agent 安全

- [ ] 模型生成的工具参数是否再次校验；
- [ ] 工具权限是否由服务端决定；
- [ ] 是否限制 Agent 步数、时间和费用；
- [ ] 是否防止副作用工具重复执行；
- [ ] 日志是否避免记录令牌、完整提示词和敏感对话。

## 15. 判断分层是否健康的四个问题

最后用四个问题做快速判断：

1. 修改 HTTP 路径会不会影响模型调用代码？
2. 更换数据库会不会迫使我修改 Router？
3. 更换模型供应商会不会影响会话业务规则？
4. Service 能否脱离 FastAPI，被测试、命令行或后台任务直接调用？

如果前三个答案是“不会”，第四个答案是“可以”，分层通常已经比较健康。

不要追求一次设计出最终架构。先保证依赖方向清晰、边界可以测试，再根据真实变化逐步拆分，这比套用任何固定目录模板都更可靠。
