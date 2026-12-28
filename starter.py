import asyncio
import os
from pathlib import Path

from dotenv import load_dotenv
from llama_index.core import SimpleDirectoryReader, VectorStoreIndex
from llama_index.core.agent.workflow import FunctionAgent, ToolCall, ToolCallResult
from llama_index.embeddings.openai_like import OpenAILikeEmbedding
from llama_index.llms.openai_like import OpenAILike


def multiply(a: float, b: float) -> float:
    """Useful for multiplying two numbers."""
    return a * b


def build_agent() -> FunctionAgent:
    root = Path(__file__).resolve().parent
    load_dotenv(root / ".env")
    required = ("LLM_MODEL", "LLM_BASE_URL", "LLM_API_KEY", "EMBEDDING_MODEL")
    missing = [key for key in required if not os.getenv(key, "").strip()]
    if missing:
        raise ValueError(f"请检查 .env 中的必填配置：{', '.join(missing)}")

    # 聊天和嵌入复用同一个服务地址和密钥，各自使用对应的模型 ID。
    llm = OpenAILike(
        model=os.environ["LLM_MODEL"],
        api_base=os.environ["LLM_BASE_URL"],
        api_key=os.environ["LLM_API_KEY"],
        is_chat_model=True,
        is_function_calling_model=True,
    )
    embed_model = OpenAILikeEmbedding(
        model_name=os.environ["EMBEDDING_MODEL"],
        api_base=os.environ["LLM_BASE_URL"],
        api_key=os.environ["LLM_API_KEY"],
    )

    # 建索引和检索使用同一套嵌入配置，检索后的回答由聊天模型生成。
    documents = SimpleDirectoryReader(root / "data").load_data()
    index = VectorStoreIndex.from_documents(documents, embed_model=embed_model)
    query_engine = index.as_query_engine(llm=llm)

    async def search_documents(query: str) -> str:
        """Answer questions about Paul Graham's essay using the document index."""
        response = await query_engine.aquery(query)
        for hit in response.source_nodes:
            source = hit.node.metadata.get("file_name", "来源未知")
            print(f"[检索来源] {source}，相似度 {hit.get_score():.3f}", flush=True)
        return str(response)

    return FunctionAgent(
        tools=[multiply, search_documents],
        llm=llm,
        system_prompt=(
            "You are a helpful assistant that can perform calculations "
            "and search through documents to answer questions. "
            "Use search_documents for the essay and multiply for arithmetic."
        ),
        streaming=False,
    )


async def main() -> None:
    agent = build_agent()
    handler = agent.run(
        user_msg="What did the author do in college? Also, what's 7 * 8?"
    )
    async for event in handler.stream_events():
        if isinstance(event, ToolCall):
            print(f"[工具调用] {event.tool_name}，参数 {event.tool_kwargs}", flush=True)
        elif isinstance(event, ToolCallResult):
            status = "工具错误" if event.tool_output.is_error else "工具结果"
            print(f"[{status}] {event.tool_name} → {event.tool_output}", flush=True)

    response = await handler
    print(f"[最终回答] {response}")


if __name__ == "__main__":
    asyncio.run(main())
