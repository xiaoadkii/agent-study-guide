import asyncio
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from dotenv import load_dotenv
from llama_index.core import (
    SimpleDirectoryReader, StorageContext, VectorStoreIndex, load_index_from_storage,
)
from llama_index.core.agent.workflow import FunctionAgent, ToolCall, ToolCallResult
from llama_index.embeddings.openai_like import OpenAILikeEmbedding
from llama_index.llms.openai_like import OpenAILike

# 定义tool
def multiply(a: float, b: float) -> float:
    """Useful for multiplying two numbers."""
    return a * b

# 加载或者构建索引
def load_or_build_index(root: Path, embed_model: OpenAILikeEmbedding) -> VectorStoreIndex:
    # 本地向量路径
    storage_dir = root / "storage"
    # 记录向量的生成配置，密钥由 .env 提供。
    embedding_config = {"model": embed_model.model_name, "api_base": embed_model.api_base}

    if not storage_dir.exists():
        print("[索引] 正在读取文档并生成向量", flush=True)
        # 加载documents
        documents = SimpleDirectoryReader(root / "data").load_data()
        # 从documents中构建索引
        index = VectorStoreIndex.from_documents(documents, embed_model=embed_model)

        # 先写到临时目录，全部文件保存成功后再发布索引。
        with TemporaryDirectory(prefix=".storage-", dir=root) as temp_dir:
            staged_dir = Path(temp_dir) / "index"
            print(f"临时目录为：{staged_dir}")            
            index.storage_context.persist(persist_dir=staged_dir)
            (staged_dir / "embedding-config.json").write_text(
                # 将对象转换为 JSON 字符串
                json.dumps(embedding_config, ensure_ascii=False),
                encoding="utf-8",
            )
            try:
                staged_dir.rename(storage_dir)
            except OSError:
                # 如果另一进程已写完索引，读取它保存的版本。
                if not storage_dir.is_dir():
                    raise
            else:
                print(f"[索引] 已保存到 {storage_dir}", flush=True)
                return index

    config_path = storage_dir / "embedding-config.json"
    try:
        if config_path.is_file():
            saved_config = json.loads(config_path.read_text(encoding="utf-8"))
            if saved_config != embedding_config:
                raise ValueError("当前嵌入模型或接口地址与索引中记录的不一致")
        storage_context = StorageContext.from_defaults(persist_dir=str(storage_dir))
        index = load_index_from_storage(storage_context, embed_model=embed_model)
        if not isinstance(index, VectorStoreIndex):
            raise ValueError("已保存的索引类型不是 VectorStoreIndex")
    except (OSError, ValueError, KeyError) as exc:
        raise RuntimeError(f"无法加载 {storage_dir}。可将该目录改名备份后再重建索引。原因：{exc}") from exc

    print(f"[索引] 已从 {storage_dir} 加载", flush=True)
    return index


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

    # 加载或建立向量索引。检索后的回答继续使用聊天模型生成。
    index = load_or_build_index(root, embed_model)
    query_engine = index.as_query_engine(llm=llm)
    # 只找出原文
    # retriever = index.as_retriever(similarity_top_k=3)
    # hits = await retriever.aretrieve(question)

    async def search_documents(query: str) -> str:
        """Answer questions about Paul Graham's essay using the document index."""
        # 找出原文，并根据原文写答案
        # query_engine = index.as_query_engine(llm=llm)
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
