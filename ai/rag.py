import os
import glob
from pathlib import Path
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
import numpy as np

KNOWLEDGE_DIR = Path(__file__).parent.parent / "knowledge_base"
TOP_K = 3


class RAGSystem:
    """TF-IDF retrieval over local knowledge_base/ text files."""

    def __init__(self):
        self.chunks: list[str] = []
        self.vectorizer: TfidfVectorizer | None = None
        self.tfidf_matrix = None

    def _load_documents(self) -> list[str]:
        chunks = []
        for filepath in sorted(KNOWLEDGE_DIR.glob("*.txt")):
            source = filepath.stem.replace("_", " ").title()
            text = filepath.read_text(encoding="utf-8")
            for paragraph in text.split("\n\n"):
                paragraph = paragraph.strip()
                if len(paragraph) > 50:
                    chunks.append(f"[{source}] {paragraph}")
        return chunks

    def build_index(self) -> None:
        self.chunks = self._load_documents()
        if not self.chunks:
            return
        self.vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
        self.tfidf_matrix = self.vectorizer.fit_transform(self.chunks)

    def retrieve(self, query: str, top_k: int = TOP_K) -> list[str]:
        if not self.chunks or self.vectorizer is None:
            return []
        query_vec = self.vectorizer.transform([query])
        scores = cosine_similarity(query_vec, self.tfidf_matrix).flatten()
        top_indices = scores.argsort()[-top_k:][::-1]
        return [self.chunks[i] for i in top_indices if scores[i] > 0.0]

    def format_context(self, query: str) -> str:
        results = self.retrieve(query)
        if not results:
            return ""
        joined = "\n---\n".join(results)
        return f"RELEVANT PET CARE KNOWLEDGE:\n{joined}\n"
