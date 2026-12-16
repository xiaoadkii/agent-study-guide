# SQLAlchemy 快速学习文档｜给 Agent 保存对话历史

[FastAPI 快速上手](fastapi-quickstart.md) 里的对话接口只处理当前消息。这篇练习会让用户在应用重启后仍能查到自己的历史消息。

本篇用 **SQLAlchemy 2.0 ORM + SQLite** 做练习。先跑通一个小程序，再把它接到 FastAPI。无需安装数据库服务器，也不调用真实模型。

| 你想解决的问题 | 从这里开始 |
| --- | --- |
| 怎样把 Python 对象存进数据库？ | [1 · 运行示例](#start) → [2 · 读懂模型](#models) |
| 怎么查、改、删？失败时怎么撤销？ | [3 · 增删改查](#crud) → [4 · 事务](#transaction) |
| 怎样高效读取一段历史？ | [5 · 关联查询、分页和索引](#query) |
| 如何接上对话接口？ | [6 · FastAPI](#api) → [7 · 异步访问](#async) |
| 真正接入模型前还要注意什么？ | [8 · Agent 的事务边界](#agent) → [9 · 迁移与排错](#migration) → [10 · 自测](#practice) |

> **先分清两个“会话”**　本文用 `Conversation` 表示用户能反复打开的对话，用 `Session` 表示 SQLAlchemy 管理数据库操作的工作单元。用户聊了一周，可以始终使用同一个 `conversation_id`。每次请求都可以新建并关闭自己的 `Session`。

<a id="start"></a>

## 1. 先保存一轮对话，再用新 Session 读回来

在项目根目录新建练习文件 `chat_db.py`，复制下面的完整代码。所有命令都在同一目录执行。示例适用于项目的 Python 3.12。

```python
from sqlalchemy import (
    CheckConstraint, ForeignKey, Index, String, Text,
    create_engine, event, select,
)
from sqlalchemy.orm import (
    DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker,
)


class Base(DeclarativeBase):
    pass


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner: Mapped[str] = mapped_column(String(64), index=True)
    title: Mapped[str] = mapped_column(String(100))
    messages: Mapped[list["Message"]] = relationship(
        back_populates="conversation",
        order_by="Message.id",
        cascade="all, delete-orphan",
    )


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        CheckConstraint("role IN ('user', 'assistant')", name="ck_role"),
        Index("ix_messages_conversation_id_id", "conversation_id", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id"))
    role: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(Text)
    conversation: Mapped[Conversation] = relationship(back_populates="messages")


engine = create_engine("sqlite:///./chat_lab.db", echo=False)
SessionLocal = sessionmaker(bind=engine)


@event.listens_for(engine, "connect")
def enable_foreign_keys(connection, _):
    # SQLite 的外键检查需要在每条新连接上开启
    previous = connection.autocommit
    connection.autocommit = True
    try:
        connection.execute("PRAGMA foreign_keys=ON")
    finally:
        connection.autocommit = previous


def init_db():
    Base.metadata.create_all(engine)


def seed() -> int:
    with SessionLocal.begin() as db:
        chat = Conversation(owner="alice", title="学习 SQLAlchemy")
        chat.messages = [
            Message(role="user", content="什么是 ORM？"),
            Message(role="assistant", content="把 Python 对象映射到数据库表。"),
        ]
        db.add(chat)
        db.flush()
        chat_id = chat.id
    return chat_id


if __name__ == "__main__":
    init_db()
    chat_id = seed()
    with SessionLocal() as db:
        stmt = (
            select(Message)
            .join(Message.conversation)
            .where(Conversation.owner == "alice", Conversation.id == chat_id)
            .order_by(Message.id)
        )
        print("conversation_id =", chat_id)
        for msg in db.scalars(stmt):
            print(msg.role, msg.content)
```

运行时可以让 uv 临时提供依赖，项目的 `pyproject.toml` 和 `uv.lock` 不需要新增 SQLAlchemy。

```powershell
uv run --locked --with "sqlalchemy>=2.0,<2.1" python chat_db.py
```

全新数据库的预期输出如下。

```text
conversation_id = 1
user 什么是 ORM？
assistant 把 Python 对象映射到数据库表。
```

**观察持久化**　再执行一次，程序会新增一条对话，ID 通常变成 2。数据保存在当前目录的 `chat_lab.db`，后面的练习会继续使用它。请勿将含有用户消息的数据库文件提交到 Git。想观察实际 SQL，可以临时改成 `echo=True`，注意日志也会显示参数内容。

如果决定在项目里正式使用同步版，执行 `uv add "sqlalchemy>=2.0,<2.1"`。之后可直接用 `uv run python chat_db.py`。后文继续采用临时依赖方式。

<a id="models"></a>

## 2. 从两张表读懂 ORM

SQLAlchemy 的 **Core** 提供连接、表和 SQL 表达式。**ORM** 在此基础上把类映射到表，把实例映射到行，并跟踪对象的变化。本文使用 2.0 风格的 `select()` 和 `Session`。

```text
conversations                         messages
id  owner  title                      id  conversation_id  role       content
 1  alice  学习 SQLAlchemy             1         1          user       什么是 ORM？
                                      2         1          assistant  把 Python 对象…
       一条对话  ──────────────  对应多条消息
```

| 写法 | 负责什么 | 在示例中看哪里 |
| --- | --- | --- |
| `create_engine` | 创建数据库访问入口，管理方言和连接池，通常按进程复用 | `sqlite:///./chat_lab.db` 是相对路径 |
| `DeclarativeBase` | 收集映射表的元数据 | `Base.metadata.create_all(engine)` 创建缺失的表 |
| `Mapped[T]` | 标注 ORM 属性类型 | `Mapped[str]` 通常推导为非空，`Mapped[Optional[str]]` 通常允许 NULL |
| `mapped_column` | 配置列类型、主键、索引、默认值等 | `primary_key=True` 唯一定位一行 |
| `ForeignKey` | 在数据库中关联两张表 | `messages.conversation_id` 引用 `conversations.id` |
| `relationship` | 通过 Python 属性访问关联对象 | `chat.messages` 是列表，`msg.conversation` 是单个对象 |
| `sessionmaker` | 配置一个可复用的 Session 工厂 | 每次 `SessionLocal()` 得到独立 Session |

**为什么只调用了一次 `db.add(chat)`？** 两条消息已经通过 `chat.messages` 关联到父对象。ORM 把它们一起加入 Session，先插入对话取得主键，再把主键填入两条消息的外键。`back_populates` 让两端属性保持对应。

这里还有三条容易忽略的规则。

- `CheckConstraint` 限制角色只能是 `user` 或 `assistant`。要存工具消息，需要同步扩展数据库约束和应用校验。
- `cascade="all, delete-orphan"` 让 ORM 删除对话时连同消息一起删除，从集合移除消息也会删除对应记录。批量 SQL 删除不会触发这套 ORM 行为，数据库级联要另外配置。
- SQLite 通常不会强制执行 `String(100)` 的长度上限。输入端用 Pydantic 限制长度，必须由数据库保证的约束可用 `CheckConstraint` 明确表达。

<a id="crud"></a>

## 3. 用同一个对象练习增删改查

将这一节的代码保存为 `crud_lab.py`。程序只修改、删除自己创建的临时对话，不会删除第 1 节的数据。

```python
from sqlalchemy import select
from chat_db import Conversation, Message, SessionLocal, init_db

init_db()

# 新增。离开 begin 块时自动提交
with SessionLocal.begin() as db:
    chat = Conversation(owner="alice", title="临时练习")
    db.add(chat)
    db.flush()
    cid = chat.id

# 查询并修改。where 中的两个条件是 AND 关系
stmt = select(Conversation).where(
    Conversation.id == cid, Conversation.owner == "alice"
)
with SessionLocal.begin() as db:
    chat = db.scalars(stmt).one()
    chat.title = "更新后的标题"
    db.add(Message(conversation_id=cid, role="user", content="你好"))

# 从新的 Session 读取刚才提交的数据，再删除这条对话
with SessionLocal.begin() as db:
    chat = db.scalars(stmt).one()
    print(chat.title, chat.messages[0].content)
    db.delete(chat)

with SessionLocal() as db:
    assert db.get(Conversation, cid) is None
    assert db.scalar(select(Message.id).where(Message.conversation_id == cid)) is None
    print("OK")
```

```powershell
uv run --locked --with "sqlalchemy>=2.0,<2.1" python crud_lab.py
```

`select(...)` 只构造 SQL 表达式，交给 Session 才执行。查询到的 `chat` 已经由当前 Session 跟踪，修改 `chat.title` 后提交就会产生 UPDATE，无需再次 `add`。

### 查一条、查多条还是只要某几列？

| 需求 | 典型写法 | 结果 |
| --- | --- | --- |
| 按主键查找 | `db.get(Conversation, cid)` | 实例或 `None`，不会自动检查用户归属 |
| 多行对象 | `db.scalars(select(Message)).all()` | 消息对象列表 |
| 至多一条 | `db.scalars(stmt).one_or_none()` | 零条返回 `None`，多条抛错 |
| 严格一条 | `db.scalars(stmt).one()` | 零条或多条均抛错 |
| 取第一行的第一列 | `db.scalar(stmt.limit(1))` | 一个值或 `None`，先排序才能确定取哪条 |
| 多列 | `db.execute(select(Message.id, Message.role)).all()` | 每行有两列，可以解包 |
| 按字段名读取 | `db.execute(stmt).mappings().all()` | 每行是只读映射，常用于选定多列 |

**容易写错的一行**　`db.scalars(select(Message.id, Message.content))` 只取每行第一列，结果里没有正文。要同时拿到两列，用 `db.execute(...)`。

常用条件还有 `Message.role.in_(["user", "assistant"])`、`Conversation.title.contains("学习")` 和 `column.is_(None)`。多个条件取“或”用 `or_(条件一, 条件二)`。用户提供的值用表达式绑定，别用 f-string 拼 SQL。动态排序字段可用字典把外部名称映射到允许的列。

<a id="transaction"></a>

## 4. 事务提交前，为什么拿到 ID 仍可能查不到记录？

| 操作 | 发生了什么 |
| --- | --- |
| `db.add(obj)` | 把新对象加入 Session，通常还没有执行 INSERT |
| `db.flush()` | 将待写入的变化发给数据库，可以拿到自增 ID，仍可回滚 |
| `db.refresh(obj)` | 重新查询并覆盖对象属性，适合读取数据库生成的值 |
| `db.commit()` | 先 flush 再提交。默认会让对象属性过期，再读取可能发 SQL |
| `db.rollback()` | 撤销当前事务中尚未提交的修改 |
| `db.close()` | 释放资源、让对象脱离 Session，未提交的事务不会自动保存 |

`with SessionLocal() as db` 负责关闭 Session，适合读取。`with SessionLocal.begin() as db` 还负责管理一次事务，正常退出提交，异常退出回滚。把几次必须一起成功的写操作放在同一块里，避免每个函数分别提交。

### 亲手制造一次写入失败

在 `crud_lab.py` 末尾追加以下代码再运行。第一条 INSERT 已拿到主键，第二条违反角色约束。最后的断言会确认第一条也被撤销。

```python
from sqlalchemy.exc import IntegrityError

try:
    with SessionLocal.begin() as db:
        chat = Conversation(owner="alice", title="测试回滚")
        db.add(chat)
        db.flush()
        failed_id = chat.id
        db.add(Message(conversation_id=failed_id, role="invalid", content="测试"))
        db.flush()
except IntegrityError as exc:
    print("约束错误，事务已回滚", exc.orig)
else:
    raise AssertionError("应该触发角色约束")

with SessionLocal() as db:
    assert db.get(Conversation, failed_id) is None
```

在事务块**外面**捕获异常，让上下文管理器先完成回滚。若手动管理事务，flush 失败后必须先 `db.rollback()` 才能继续使用这个 Session。另一个常见现象是发查询时提前报写入错误，因为 ORM 在执行某些查询前会自动 flush。

<a id="query"></a>

## 5. 从“能查到”到“只查需要的历史”

下面两段可依次追加到 `crud_lab.py`。确保已运行第 1 节且保留了对话 1。

### 最近 N 条消息与向前翻页

```python
def history(owner: str, cid: int, before: int | None = None, limit: int = 20):
    if not 1 <= limit <= 100:
        raise ValueError("limit must be 1..100")
    stmt = (
        select(Message.id, Message.role, Message.content)
        .join(Message.conversation)
        .where(Conversation.owner == owner, Message.conversation_id == cid)
    )
    if before is not None:
        stmt = stmt.where(Message.id < before)
    with SessionLocal() as db:
        rows = db.execute(stmt.order_by(Message.id.desc()).limit(limit)).all()
        return [dict(row._mapping) for row in reversed(rows)]


page = history("alice", 1, limit=1)
if page:
    print("最新一条", page)
    print("更早一条", history("alice", 1, before=page[0]["id"], limit=1))
assert history("bob", 1) == []
```

例如 ID 为 1 至 5，取最近两条，数据库降序取到 `[5, 4]`，Python 反转成 `[4, 5]` 交给模型。下一页使用 `before=4`，结果是 `[2, 3]`。这里假设 ID 顺序就是对话顺序。正式服务若允许并发写入，可给每条对话分配独立的消息序号。

第 1 节的复合索引 `(conversation_id, id)` 对应“先按对话筛选，再按 ID 查范围和排序”。索引也会增加写入成本，数据量大时建议检查查询计划。进入模型前还要计算 token，保留完整的工具请求与结果，避免从中间截断一轮工具调用。

### 联表统计与 N+1 查询

```python
from sqlalchemy import func
from sqlalchemy.orm import selectinload

with SessionLocal() as db:
    counts = (
        select(Conversation.id, Conversation.title, func.count(Message.id))
        .outerjoin(Conversation.messages)
        .where(Conversation.owner == "alice")
        .group_by(Conversation.id, Conversation.title)
        .order_by(Conversation.id)
    )
    for cid, title, total in db.execute(counts):
        print(cid, title, total)

    stmt = (
        select(Conversation)
        .where(Conversation.owner == "alice")
        .order_by(Conversation.id)
        .limit(5)
        .options(selectinload(Conversation.messages))
    )
    for chat in db.scalars(stmt):
        print(chat.title, len(chat.messages))
```

`outerjoin` 保留还没有消息的对话。用 `count(Message.id)` 忽略空值，这些对话的计数才是 0。

如果先查 N 条对话，再循环访问尚未加载的 `chat.messages`，可能额外发出 N 次查询。`selectinload` 会批量加载关联消息。对上面的 5 条对话，通常共需两次查询。只展示数量时直接用聚合查询，别把所有正文加载进内存。若改用 `joinedload` 加载集合，要用 `db.scalars(stmt).unique().all()` 去重。

<a id="api"></a>

## 6. 接入 FastAPI，按请求管理 Session

先运行第 1 节生成对话 1。把下面代码保存为项目根目录的 `chat_api.py`。为了专注数据库操作，示例把用户固定为 Alice，只允许本机练习。实际接入时将 `demo_user` 替换为经过身份验证的 `current_user`，不要让请求体指定用户或助手角色。

```python
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from chat_db import Conversation, Message, SessionLocal

app = FastAPI()


def get_db():
    with SessionLocal() as db:
        yield db


def demo_user() -> str:
    return "alice"


DB = Annotated[Session, Depends(get_db)]
User = Annotated[str, Depends(demo_user)]


class MessageIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    content: str = Field(min_length=1, max_length=2000)


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    role: str
    content: str


def check_owner(db: Session, cid: int, user: str):
    stmt = select(Conversation.id).where(
        Conversation.id == cid, Conversation.owner == user
    )
    if db.scalar(stmt) is None:
        raise HTTPException(404, "Conversation not found")


@app.post("/conversations/{cid}/messages", status_code=201)
def append(cid: int, body: MessageIn, db: DB, user: User) -> MessageOut:
    with db.begin():
        check_owner(db, cid, user)
        msg = Message(conversation_id=cid, role="user", content=body.content)
        db.add(msg)
        db.flush()
        result = MessageOut.model_validate(msg)
    return result


@app.get("/conversations/{cid}/messages")
def recent(
    cid: int, db: DB, user: User,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[MessageOut]:
    check_owner(db, cid, user)
    stmt = (
        select(Message).where(Message.conversation_id == cid)
        .order_by(Message.id.desc()).limit(limit)
    )
    return [MessageOut.model_validate(m) for m in reversed(db.scalars(stmt).all())]
```

```powershell
uv run --locked --with "sqlalchemy>=2.0,<2.1" uvicorn chat_api:app --reload --port 8003
```

打开 [Swagger UI](http://127.0.0.1:8003/docs)，也可以在另一窗口运行以下命令。第一次请求应新增一条消息，第二次应读取到同一条消息。

```powershell
$url = "http://127.0.0.1:8003/conversations/1/messages"
Invoke-RestMethod -Method Post -Uri $url -ContentType "application/json" -Body '{"content":"hello"}'
Invoke-RestMethod -Uri "${url}?limit=1"
```

重点看这三处。

1. **每个请求独立取得 Session**。`get_db` 用 `yield` 把 Session 交给路由，结束时关闭。这里使用同步驱动，所以路由用 `def`，由 FastAPI 在线程池中运行。
2. **提交成功后才返回 201**。权限查询放在 `db.begin()` 里面。若先执行查询，Session 通常已经自动开启事务，这时再次 `begin()` 可能报错。
3. **在 Session 有效时转换响应**。`from_attributes=True` 允许 Pydantic 从 ORM 属性读取数据。提前得到 `MessageOut`，序列化时无需触发额外查询，也不会暴露其他字段。

<a id="async"></a>

## 7. 在异步 Agent 中访问数据库

如果主流程用 `async def` 调用模型，可以配合 `AsyncSession`。ORM 模型可以复用，需要替换引擎、驱动和 Session 工厂。下面是只读示例，保存为 `async_lab.py`，复用第 1 节的数据。

```python
import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from chat_db import Conversation, Message

engine = create_async_engine("sqlite+aiosqlite:///./chat_lab.db")
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def read_latest(cid: int, owner: str):
    async with AsyncSessionLocal() as db:
        stmt = (
            select(Message.content)
            .join(Message.conversation)
            .where(Message.conversation_id == cid, Conversation.owner == owner)
            .order_by(Message.id.desc()).limit(1)
        )
        return await db.scalar(stmt)


async def main():
    try:
        print(await read_latest(1, "alice"))
        assert await read_latest(1, "bob") is None
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
```

```powershell
uv run --locked --with "sqlalchemy[asyncio]>=2.0,<2.1" --with aiosqlite python async_lab.py
```

| 同步 | 异步 |
| --- | --- |
| `with SessionLocal.begin() as db:` | `async with AsyncSessionLocal.begin() as db:` |
| `db.add(msg)` | `db.add(msg)`，登记对象时无需等待 |
| `db.flush()` | `await db.flush()` |
| `db.scalars(stmt).all()` | `(await db.scalars(stmt)).all()` |
| `db.commit()` | `await db.commit()` |
| `db.rollback()` | `await db.rollback()` |

- 每个并发任务用自己的 `AsyncSession`。用 `asyncio.gather` 同时处理多条对话时，把创建 Session 的操作放到各自的协程里。
- `expire_on_commit=False` 让已加载的属性在提交后仍可读取，不会自动加载关联数据。需要关系时用 `selectinload` 或显式 `await db.refresh(chat, ["messages"])`，避免隐式 I/O。
- 独立脚本结束时释放引擎。长时间运行的 FastAPI 服务在 `lifespan` 退出阶段释放，避免每次请求都重建连接池。
- 异步引擎有独立的连接池。扩展为写入时，要在 `engine.sync_engine` 的 `connect` 事件上为 aiosqlite 连接开启外键检查，不能直接照搬同步驱动的 `autocommit` 属性。异步也无法消除 SQLite 同一时刻只有一个写入者的限制。

<a id="agent"></a>

## 8. Agent 等模型回复时，数据库事务应该放在哪里？

假设模型生成需要 25 秒。若从读取历史开始一直占用数据库连接，哪怕大部分时间在等待网络，也会挤占连接池。SQLite 下未提交的写操作还可能阻塞其他请求。可以把一次对话拆成三个阶段。

| 阶段 | 做什么 | 失败后如何处理 |
| --- | --- | --- |
| 短事务 A | 验证归属、写入用户消息、创建状态为 `running` 的执行记录，取出历史的普通字典副本 | 失败就整体回滚，不发模型请求 |
| 事务外 | 调模型、执行已授权工具、向前端推送增量 | 超时或取消时，用独立短事务标记 `failed` 或 `cancelled` |
| 短事务 B | 保存完整助手回复、更新 token 用量和执行状态为 `succeeded` | 按执行 ID 重试保存，避免再次调用模型 |

这比示例多了一张执行表，可记录 `run_id`、`conversation_id`、`request_id`、状态和时间。几个实际问题值得提前设计。

- **用户双击发送**　给 `(conversation_id, request_id)` 加唯一约束。相同请求重试时查询已有执行记录，避免重复插入。先查再插仍有并发竞争，最终要由数据库约束兜底。
- **流式生成中断**　按段或按时间保存检查点，标明内容是否完整。避免为每个 token 单独提交一次。若进程突然退出，可按心跳时间识别长时间停在 `running` 的记录。
- **同一对话并发生成**　可以限制同一对话只运行一个任务，或在保存时检查版本，避免旧回复覆盖新状态。
- **外部工具产生副作用**　数据库回滚无法撤销已经发出的邮件。记录工具调用 ID、参数摘要和结果，重试前核对外部执行状态。
- **长期记忆和审计**　对话原文、摘要、工具记录分开管理。日志避免输出密钥和完整对话。对删除和保留周期有要求时，先确认级联删除是否符合实际需求。

<a id="migration"></a>

## 9. 表结构变化与常见报错

### 为什么给模型增加字段后数据库没变化？

`create_all()` 可以创建缺失的表，已有表增加列、重命名或修改约束通常需要迁移。正式项目常用 Alembic 记录这些变化。下面是**可选练习**，会新增项目依赖和迁移文件，使用独立的空数据库 `migration_lab.db`。

1. 在已有 `chat_db.py` 的项目根目录初始化一次。

   ```powershell
   uv add "sqlalchemy>=2.0,<2.1" alembic
   uv run alembic init migrations
   ```

2. 在 `alembic.ini` 设置 `sqlalchemy.url = sqlite:///./migration_lab.db`。在 `migrations/env.py` 中导入 `from chat_db import Base`，并把 `target_metadata = None` 改为 `target_metadata = Base.metadata`。在生成首个迁移之前，保持目标数据库为空。
3. 生成初始版本。检查 `migrations/versions/` 中生成的 `upgrade()` 是否会创建两张表，确认后执行升级。

   ```powershell
   uv run alembic revision --autogenerate -m "create conversations and messages"
   uv run alembic upgrade head
   uv run alembic current
   ```

4. 在 `Conversation` 中新增 `summary: Mapped[str | None] = mapped_column(Text)`，再次运行 `revision --autogenerate`，这次将说明改为 `"add conversation summary"`。确认只新增需要的列后再执行 `upgrade head`。

自动生成的迁移需要人工审查，尤其是重命名和删除列。SQLite 的部分修改需要 Alembic 的批量迁移模式。实际应用始终要让迁移工具和服务指向同一个目标数据库。这里刻意分开两个库，避免影响最初练习的数据。

### 排错速查

| 症状 | 优先检查 |
| --- | --- |
| `ModuleNotFoundError: sqlalchemy` | 临时依赖只对本次命令生效，下一条命令也要写 `--with` |
| `no such table` | 当前工作目录、数据库路径、是否运行过建表或迁移 |
| `no such column` | 模型和数据库版本是否一致 |
| `IntegrityError` | 外键、唯一、非空、检查约束，查看原始异常 `exc.orig` |
| `PendingRollbackError` | 上次写入失败后是否完成回滚 |
| `DetachedInstanceError` | Session 已结束却仍在访问过期或未加载的属性 |
| `MissingGreenlet` | 异步代码是否因访问关联属性而隐式发起查询 |
| `database is locked` | SQLite 是否同时写入、是否在事务里等待模型 |
| 接口越用越慢 | 检查 N+1 查询、无上限的历史加载、连接是否及时释放 |

<a id="practice"></a>

## 10. 先自动验证，再独立练习

把下面的代码放入 `check_chat.py`，与 `chat_api.py` 和 `chat_db.py` 并列。测试会向对话 1 **新增一条练习消息**，请使用第 1 节的练习库。测试直接调用应用，无需启动 Uvicorn。

```python
from fastapi.testclient import TestClient
from chat_api import app, demo_user

path = "/conversations/1/messages"
with TestClient(app) as client:
    saved = client.post(path, json={"content": " hello "})
    assert saved.status_code == 201
    assert saved.json()["content"] == "hello"
    assert client.get(path, params={"limit": 1}).json() == [saved.json()]
    assert client.post(path, json={"content": "  "}).status_code == 422
    assert client.get(path, params={"limit": 0}).status_code == 422

    app.dependency_overrides[demo_user] = lambda: "bob"
    try:
        assert client.get(path).status_code == 404
        assert client.post(path, json={"content": "hi"}).status_code == 404
    finally:
        app.dependency_overrides.pop(demo_user)

print("OK")
```

```powershell
uv run --locked --with "sqlalchemy>=2.0,<2.1" python check_chat.py
```

**三个练习**

1. **查询**　给第 6 节的 GET 接口增加 `before` 参数，复用第 5 节的思路。连续翻两页，确认没有重复消息。
2. **事务**　写一个函数，在同一事务里新增一条用户消息和一条助手回复。第二条角色故意填错，验证两条都没有写入。
3. **集成**　接入 [FastAPI 指南](fastapi-quickstart.md) 的模拟生成器。保存用户消息后释放连接，流式输出结束时再保存完整回复。验证刷新页面后能查到历史，另一位用户无法访问。

### 官方资料

[SQLAlchemy 2.0 教程](https://docs.sqlalchemy.org/en/20/tutorial/) · [ORM 快速入门](https://docs.sqlalchemy.org/en/20/orm/quickstart.html) · [Session 基础](https://docs.sqlalchemy.org/en/20/orm/session_basics.html) · [加载关联对象](https://docs.sqlalchemy.org/en/20/orm/queryguide/relationships.html) · [异步 ORM](https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html) · [SQLite 方言](https://docs.sqlalchemy.org/en/20/dialects/sqlite.html) · [Alembic 迁移](https://alembic.sqlalchemy.org/en/latest/autogenerate.html)
