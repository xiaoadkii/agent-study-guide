# asyncio 是 Python 标准库中的异步 I/O 框架。
# 这里使用它的 sleep() 模拟“等待模型返回结果”，等待期间不会阻塞事件循环。
import asyncio
# AsyncIterato r[str] 是类型标注，表示“可以异步地逐个产出字符串的迭代器”。
from collections.abc import AsyncIterator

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

