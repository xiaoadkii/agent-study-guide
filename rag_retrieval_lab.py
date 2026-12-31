# 混合文档检索练习。先把 PDF 和 Markdown 切成片段，再比较向量排序与可选的重排结果。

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


# 固定一组问题。改变分块或重排设置时，仍用同一组题目做公平对照。
QUESTIONS = [
    "来访同事用手机上网，连哪个网络，到哪里拿口令？",
    "出差参会打车花了 320 元，需要谁批准？",
    "周三 22:15 能提交新查询吗？",
    "ERR-204 怎么处理？",
]


def show_hits(label, hits):
    # label 是本组结果的标题，hits 里的每一项包含命中的片段和分数。
    print(f"  {label}")
    # enumerate() 同时给出序号和元素。start=1 让终端上的排名从 1 开始。
    for rank, hit in enumerate(hits, start=1):
        meta = hit.node.metadata
        # get() 在键不存在时返回 None。or 从左到右选第一个非空值。
        # 优先显示 PDF 页码，其次显示 Markdown 的标题路径，最后用空字符串。
        location = meta.get("page_label") or meta.get("header_path") or ""
        # split() 按空白拆开，join() 用单个空格接回去。[:180] 只截短打印的预览。
        excerpt = " ".join(hit.node.get_content().split())[:180]
        print(f"  {rank}. {meta.get('file_name')} {location} | {excerpt}")


def main():
    # 1. 读取命令行参数。type=int 会把终端里的参数值转换成整数。
    parser = argparse.ArgumentParser()
    parser.add_argument("--chunk-size", type=int, default=256)
    parser.add_argument("--overlap", type=int, default=32)
    # store_true 是开关。命令里带了旗标就是 True，省略就是 False。
    parser.add_argument("--by-heading", action="store_true")
    parser.add_argument("--rerank", action="store_true")
    # 参数名里的连字符会变成下划线，例如 --by-heading 对应 args.by_heading。
    args = parser.parse_args()

    # 2. 按脚本所在位置找配置和资料，从别的目录启动也能找到同一份文件。
    # __file__ 是当前脚本的路径，resolve() 转成绝对路径，parent 取上一级目录。
    root = Path(__file__).resolve().parent
    # Path 上的 / 用于拼接路径。load_dotenv() 默认保留进程里已有的同名变量。
    load_dotenv(root / ".env")
    folder = root / "rag_lab_data"
    # glob() 找匹配扩展名的文件，sorted() 返回按路径排序后的列表。
    pdf_files = sorted(folder.glob("*.pdf"))
    md_files = sorted(folder.glob("*.md"))
    # 空列表在条件判断中是 False。任一类文件没找到就给出提示。
    if not pdf_files or not md_files:
        parser.error("请在 rag_lab_data 里放好 PDF 和 Markdown 文件")

    # PDFReader 按页读取 PDF 的文字层，每页得到一个 Document，并保留页标签。
    pdf_reader = PDFReader(return_full_document=False)
    # 两个 for 就是两层循环。外层遍历每份 PDF，内层遍历读到的每一页。
    # 等价于先写 pages = []，再用两层 for 对每一页执行 pages.append(page)。
    pages = [page for path in pdf_files for page in pdf_reader.load_data(file=path)]
    for page in pages:
        # strip() 去掉两端空白，纯空白页也会被识别出来。
        if not page.text.strip():
            print("空白或无文字层，请检查", page.metadata)

    # 对每份 Markdown 文件构造一个 Document，由正文和用于追溯来源的元数据组成。
    # utf-8-sig 兼容开头有 BOM 的 UTF-8 文件。
    markdown = [
        Document(
            text=path.read_text(encoding="utf-8-sig"),
            metadata={"file_name": path.name},
        )
        for path in md_files
    ]

    # 3. 决定怎样切分。Python 条件表达式的结构是「条件成立时的值 if 条件 else 另一个值」。
    # 带 --by-heading 时先按 Markdown 标题切成章节，否则直接使用整份 Markdown 文档。
    sections = MarkdownNodeParser().get_nodes_from_documents(markdown) if args.by_heading else markdown
    # chunk_size 和 chunk_overlap 都按 token 计量。重叠让相邻片段保留部分上下文。
    splitter = SentenceSplitter(chunk_size=args.chunk_size, chunk_overlap=args.overlap)
    # 在列表里用 * 把元素依次展开。[*pages, *sections] 是一份扁平列表。
    # 每个页面或章节在自己的范围里分块，结果是供索引使用的 Node 列表。
    nodes = splitter.get_nodes_from_documents([*pages, *sections])
    print(f"读取 {len(pages)} 个 PDF 页面、{len(markdown)} 个 MD 文件，得到 {len(nodes)} 个片段")

    # 4. 分开读取两类模型配置。聊天模型给重排评分，嵌入模型生成向量。
    # os.environ 像字典一样通过键取值。必需变量缺失时会报 KeyError。
    model_config = {
        "api_base": os.environ["LLM_BASE_URL"],
        "api_key": os.environ["LLM_API_KEY"],
    }

    embed_model_config = {
            "api_base": os.environ["EMBEDDING_BASE_URL"],
            "api_key": os.environ["EMBEDDING_API_KEY"],
        }
    # ** 把字典展开成关键字参数，等同于把 api_base=...、api_key=... 逐项传进去。
    embed_model = OpenAILikeEmbedding(model_name=os.environ["EMBEDDING_MODEL"], **embed_model_config)
    # nodes 已经切分好，直接交给索引生成文档向量。这份实验索引在本次运行中保存在内存里。
    index = VectorStoreIndex(nodes, embed_model=embed_model)
    # Retriever 每题取最多 6 个向量相似度较高的候选，还没有生成用户答案。
    retriever = index.as_retriever(similarity_top_k=6)

    # 5. 根据开关决定是否创建重排器。None 表示这次只看向量排序。
    reranker = None
    if args.rerank:
        print("====需要进行重排====")
        llm = OpenAILike(model=os.environ["LLM_MODEL"], is_chat_model=True, **model_config)
        # 每批最多给聊天模型看 6 个候选，评分后最多保留 3 条。
        reranker = LLMRerank(llm=llm, choice_batch_size=6, top_n=3)

    # 6. 每题对比同一批候选的排序。重排只在已召回的候选里重新选。
    for question in QUESTIONS:
        print(f"\n问题 {question}")
        candidates = retriever.retrieve(question)
        show_hits("召回候选", candidates)
        # [:3] 从开头取最多 3 条，索引 3 本身不包含在结果里。
        show_hits("向量排序前 3", candidates[:3])
        # is not None 检查是否已经创建重排器。有重排器才请求聊天模型。
        if reranker is not None:
            show_hits("重排前 3", reranker.postprocess_nodes(candidates, query_str=question))


# 直接执行文件时，Python 将 __name__ 设为 "__main__"。
# 从其他文件 import 本模块时，只加载定义，方便单独复用 show_hits() 等函数。
if __name__ == "__main__":
    main()
