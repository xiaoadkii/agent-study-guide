import re

from llama_index.core import VectorStoreIndex
from llama_index.core.embeddings import BaseEmbedding
from llama_index.core.schema import TextNode


class TopicEmbedding(BaseEmbedding):
    @staticmethod
    def encode(text: str) -> list[float]:
        words = set(re.findall(r"[a-z]+", text.lower()))
        return [float(topic in words) for topic in ("fastapi", "sqlalchemy", "notes")]

    def _get_text_embedding(self, text: str) -> list[float]:
        return self.encode(text)

    def _get_query_embedding(self, query: str) -> list[float]:
        return self.encode(query)

    async def _aget_query_embedding(self, query: str) -> list[float]:
        return self.encode(query)


nodes = [
    TextNode(
        text="FastAPI exposes the chat endpoint and streams responses.",
        metadata={"source": "fastapi.txt"},
    ),
    TextNode(
        text="SQLAlchemy stores conversations and messages in SQLite.",
        metadata={"source": "storage.txt"},
    ),
]
embed_model = TopicEmbedding()
index = VectorStoreIndex(nodes, embed_model=embed_model)
retriever = index.as_retriever(similarity_top_k=1)

for question in ("Where is the FastAPI endpoint?", "How does SQLAlchemy store messages?"):
    hit = retriever.retrieve(question)[0]
    print(question)
    print(hit.node.metadata["source"], hit.node.get_content())