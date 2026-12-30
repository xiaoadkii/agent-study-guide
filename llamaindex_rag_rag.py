import os
from pathlib import Path

from dotenv import load_dotenv
from llama_index.core import SimpleDirectoryReader, VectorStoreIndex
from llama_index.core.node_parser import SentenceSplitter
from llama_index.embeddings.openai_like import OpenAILikeEmbedding
from llama_index.llms.openai_like import OpenAILike
from llama_index.core.postprocessor import SimilarityPostprocessor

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
documents = SimpleDirectoryReader(
    root / "rag_nodes", required_exts=[".txt"], encoding="utf-8-sig"
).load_data()
# 建立索引,生成向量和chunk及metadata并存储
index = VectorStoreIndex.from_documents(
    documents,
    embed_model=embed,
    transformations=[SentenceSplitter(chunk_size=256, chunk_overlap=32)],
)
# 看一下索引里都有什么内容
for vector_id, node_id in index.index_struct.nodes_dict.items():
    vector = index.vector_store.data.embedding_dict[vector_id]
    node = index.storage_context.docstore.get_node(node_id)
    print(vector, node.metadata["file_name"], node.get_content())
# SimilarityPostprocessor：检索之后、生成答案之前，过滤掉低于阈值的片段。阈值可以根据实际情况调整    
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