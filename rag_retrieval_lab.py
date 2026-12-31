import argparse
import os
from pathlib import Path

from dotenv import load_dotenv
from llama_index.core import Document, VectorStoreIndex
from llama_index.core.node_parser import MarkdownNodeParser, SentenceSplitter
from llama_index.core.postprocessor import LLMRerank
from llama_index.embeddings.openai_like import OpenAILikeEmbedding
from llama_index.llms.openai_like import OpenAILike
from llama_index.readers.file import PDFReader


QUESTIONS = [
    "来访同事用手机上网，连哪个网络，到哪里拿口令？",
    "出差参会打车花了 320 元，需要谁批准？",
    "周三 22:15 能提交新查询吗？",
    "ERR-204 怎么处理？",
]

def show_hits(label, hits):
    print(f"  {label}")
    for rank, hit in enumerate(hits, start=1):
        meta = hit.node.metadata
        location = meta.get("page_label") or meta.get("header_path") or ""
        excerpt = " ".join(hit.node.get_content().split())[:180]
        print(f"  {rank}. {meta.get('file_name')} {location} | {excerpt}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--chunk-size", type=int, default=256)
    parser.add_argument("--overlap", type=int, default=32)
    parser.add_argument("--by-heading", action="store_true")
    parser.add_argument("--rerank", action="store_true")
    args = parser.parse_args()

    root = Path(__file__).resolve().parent
    load_dotenv(root / ".env")
    folder = root / "rag_lab_data"
    pdf_files = sorted(folder.glob("*.pdf"))
    md_files = sorted(folder.glob("*.md"))
    if not pdf_files or not md_files:
        parser.error("请在 rag_lab_data 里放好 PDF 和 Markdown 文件")

    pdf_reader = PDFReader(return_full_document=False)
    pages = [page for path in pdf_files for page in pdf_reader.load_data(file=path)]
    for page in pages:
        if not page.text.strip():
            print("空白或无文字层，请检查", page.metadata)

    markdown = [
        Document(
            text=path.read_text(encoding="utf-8-sig"),
            metadata={"file_name": path.name},
        )
        for path in md_files
    ]
    sections = MarkdownNodeParser().get_nodes_from_documents(markdown) if args.by_heading else markdown
    splitter = SentenceSplitter(chunk_size=args.chunk_size, chunk_overlap=args.overlap)
    nodes = splitter.get_nodes_from_documents([*pages, *sections])
    print(f"读取 {len(pages)} 个 PDF 页面、{len(markdown)} 个 MD 文件，得到 {len(nodes)} 个片段")

    model_config = {
        "api_base": os.environ["LLM_BASE_URL"],
        "api_key": os.environ["LLM_API_KEY"],
    }

    embed_model_config = {
            "api_base": os.environ["EMBEDDING_BASE_URL"],
            "api_key": os.environ["EMBEDDING_API_KEY"],
        }
    embed_model = OpenAILikeEmbedding(model_name=os.environ["EMBEDDING_MODEL"], **embed_model_config)
    index = VectorStoreIndex(nodes, embed_model=embed_model)
    retriever = index.as_retriever(similarity_top_k=6)

    reranker = None
    if args.rerank:
        print("====需要进行重排====")
        llm = OpenAILike(model=os.environ["LLM_MODEL"], is_chat_model=True, **model_config)
        reranker = LLMRerank(llm=llm, choice_batch_size=6, top_n=3)

    for question in QUESTIONS:
        print(f"\n问题 {question}")
        candidates = retriever.retrieve(question)
        show_hits("召回候选", candidates)
        show_hits("向量排序前 3", candidates[:3])
        if reranker is not None:
            show_hits("重排前 3", reranker.postprocess_nodes(candidates, query_str=question))


if __name__ == "__main__":
    main()