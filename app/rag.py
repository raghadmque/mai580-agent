from pathlib import Path
from dotenv import load_dotenv
from langchain_core.documents import Document
from langchain_core.vectorstores import InMemoryVectorStore
from langchain_core.tools import tool
from langgraph.config import get_stream_writer
from langchain_openai import OpenAIEmbeddings

load_dotenv()


def load_chunks(folder="data/policies", size=800, overlap=150) -> list[Document]:
    docs = []
    for path in sorted(Path(folder).glob("*.md")):
        text = path.read_text(encoding="utf-8")
        for i in range(0, len(text), size - overlap):
            docs.append(Document(text[i:i + size], metadata={"source": path.name, "start": i}))
    return docs


def build_store(size=800, overlap=150):
    vs = InMemoryVectorStore(OpenAIEmbeddings(model="text-embedding-3-small"))
    vs.add_documents(load_chunks(size=size, overlap=overlap))
    return vs


store = build_store()


def retrieve_docs(query: str, k: int = 4, vs=None) -> list[dict]:
    vs = vs or store
    return [{"source": d.metadata["source"], "text": d.page_content}
            for d in vs.similarity_search(query, k=k)]


@tool
def search_policies(query: str) -> list[dict]:
    """Search university regulations. Returns passages with their source file names."""
    from app.config import CURRENT
    docs = retrieve_docs(query, k=CURRENT["retrieval_k"])          # Stage 16
    get_stream_writer()({"event": "retrieval", "n_docs": len(docs),          # Stage 12
                         "sources": [d["source"] for d in docs], "by": "agent"})
    return docs
