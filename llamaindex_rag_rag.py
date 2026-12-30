import os
from pathlib import Path
from tempfile import TemporaryDirectory

from dotenv import load_dotenv
from llama_index.core import (
    SimpleDirectoryReader,
    StorageContext,
    VectorStoreIndex,
    load_index_from_storage,
)
from llama_index.core.node_parser import SentenceSplitter
from llama_index.embeddings.openai_like import OpenAILikeEmbedding
from llama_index.llms.openai_like import OpenAILike
from llama_index.core.postprocessor import SimilarityPostprocessor

def load_or_build_index(root: Path, embed: OpenAILikeEmbedding) -> VectorStoreIndex:
    # 固定使用脚本所在项目的目录，从其他目录启动也能加载同一份索引。
    storage_dir = root / "rag_storage"

    if not storage_dir.exists():
        # 第一次运行才加载原文、切分片段并生成文档向量。
        documents = SimpleDirectoryReader(
            root / "rag_nodes", required_exts=[".txt"], encoding="utf-8-sig"
        ).load_data()
        index = VectorStoreIndex.from_documents(
            documents,
            embed_model=embed,
            transformations=[SentenceSplitter(chunk_size=256, chunk_overlap=32)],
        )

        # 先把全部文件写入临时目录，保存成功后再改名为 rag_storage。
        with TemporaryDirectory(prefix=".storage-", dir=root) as temp_dir:
            staged_dir = Path(temp_dir) / "index"
            index.storage_context.persist(persist_dir=staged_dir)
            try:
                staged_dir.rename(storage_dir)
            except OSError:
                # 另一个进程已保存成功时，走下方的加载分支。
                if not storage_dir.is_dir():
                    raise
            else:
                print(f"[索引] 首次构建并保存到 {storage_dir}", flush=True)
                return index

    # 后续直接读回已有片段和文档向量，embed 用于给新问题生成向量。
    try:
        storage_context = StorageContext.from_defaults(persist_dir=str(storage_dir))
        index = load_index_from_storage(storage_context, embed_model=embed)
        if not isinstance(index, VectorStoreIndex):
            raise ValueError("保存的索引不是 VectorStoreIndex")
    except (OSError, ValueError, KeyError) as exc:
        raise RuntimeError(
            f"无法加载 {storage_dir}，请将该目录改名备份后重建索引。"
        ) from exc

    print(f"[索引] 已从 {storage_dir} 加载", flush=True)
    return index


root = Path(__file__).resolve().parent
load_dotenv(root / ".env")

embed = OpenAILikeEmbedding(
    model_name=os.environ["EMBEDDING_MODEL"],
    api_base=os.environ["EMBEDDING_BASE_URL"],
    api_key=os.environ["EMBEDDING_API_KEY"],
)
llm = OpenAILike(
    model=os.environ["LLM_MODEL"],
    api_base=os.environ["LLM_BASE_URL"],
    api_key=os.environ["LLM_API_KEY"],
    is_chat_model=True,
)
index = load_or_build_index(root, embed)
# 看一下索引里都有什么内容
for vector_id, node_id in index.index_struct.nodes_dict.items():
    vector = index.vector_store.data.embedding_dict[vector_id]
    node = index.storage_context.docstore.get_node(node_id)
    print(vector, node.metadata["file_name"], node.get_content())
# SimilarityPostprocessor：检索之后、生成答案之前，过滤掉低于阈值的片段。
query_engine = index.as_query_engine(llm=llm, similarity_top_k=2, node_postprocessors=[
        SimilarityPostprocessor(similarity_cutoff=0.60),
    ])

response = query_engine.query("项目用SQLAlchemy进行会话历史存储有权限控制吗？")
print(str(response))
print("======================")
for hit in response.source_nodes:
    print(hit.node.metadata.get("file_name"), hit.score)
    print(hit.node.get_content()[:500])
    print("*****************************")