# 离线检索练习。用固定关键词模拟向量，观察同一个检索器如何找出不同的原文片段。
# 两段文字已提前准备好，这个练习从 TextNode 开始。

import re

from llama_index.core import VectorStoreIndex
from llama_index.core.embeddings import BaseEmbedding
from llama_index.core.schema import TextNode


class TopicEmbedding(BaseEmbedding):
    # encode() 只用到传入的文本，因此定义成不需要 self 的静态方法。
    @staticmethod
    def encode(text: str) -> list[float]:
        # 把文本转为小写，提取英文字母组成的单词。set 让我们只关心单词是否出现。
        # 用正则找出所有连续的小写英文字母序列，返回一个字符串列表。再set去重
        words = set(re.findall(r"[a-z]+", text.lower()))
        # 三个位置固定对应 fastapi、sqlalchemy、notes。出现记 1.0，没出现记 0.0。
        # 例如 "FastAPI endpoint" 会变成 [1.0, 0.0, 0.0]。
        # 读的时候先看右边的 for。每次取一个 topic，再算左边的 float(topic in words)，把结果放进列表。topic in words 相当于 Java 的 words.contains(topic)，Python 里 float(True) 是 1.0，float(False) 是 0.0。
        return [float(topic in words) for topic in ("fastapi", "sqlalchemy", "notes")]

    def _get_text_embedding(self, text: str) -> list[float]:
        # 建索引时，LlamaIndex 用这个方法给每段原文生成向量。
        return self.encode(text)

    def _get_query_embedding(self, query: str) -> list[float]:
        # retrieve() 用同样的编码规则给用户的问题生成向量，才能和文档向量比较。
        return self.encode(query)

    async def _aget_query_embedding(self, query: str) -> list[float]:
        # aretrieve() 用这个异步入口。当前计算只在本地检查单词，所以函数里无需 await。
        return self.encode(query)


# 1. 准备两个可独立检索的片段。source 只是用于展示出处的标签。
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

# 2. 给片段生成向量并建立索引。后面的两次提问复用这份索引。
embed_model = TopicEmbedding()
index = VectorStoreIndex(nodes, embed_model=embed_model)
# 看到索引里到底是怎么存的
# [1.0, 0.0, 0.0] fastapi.txt FastAPI exposes the chat endpoint and streams responses.                                  
# [0.0, 1.0, 0.0] storage.txt SQLAlchemy stores conversations and messages in SQLite.   
for vector_id, node_id in index.index_struct.nodes_dict.items():
    vector = index.vector_store.data.embedding_dict[vector_id]
    node = index.storage_context.docstore.get_node(node_id)
    print(vector, node.metadata["source"], node.get_content())
print("==================================================")
# 3. 创建检索器。top_k=1 表示每道题最多返回一个最相似的候选片段。
retriever = index.as_retriever(similarity_top_k=1)

for question in ("Where is the Fastapi endpoint?", "How does SQLAlchemy store messages?"):
    # 4. 把问题转成向量，与索引里的向量比较。retrieve() 返回带分数的候选列表。
    # 练习中的索引和查询都已准备好，所以这里直接用 [0] 取第一条。
    hit = retriever.retrieve(question)[0]
    print(question)
    # hit.node 保存命中的片段。这里打印它的来源和原文，hit.score 可以查看相似度。
    print(hit.node.metadata["source"], hit.node.get_content())
