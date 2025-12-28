from typing import Dict, Any, List
import chromadb
import httpx

from .config import CHROMA_DIR, CHROMA_COLLECTION_NAME, GROQ_API_KEY, LLM_MODEL


class RAGPipeline:
    def __init__(self):
        self.client = chromadb.PersistentClient(path=str(CHROMA_DIR))
        self.collection = self.client.get_collection(CHROMA_COLLECTION_NAME)

    def retrieve(self, query: str, k: int = 5) -> List[Dict[str, Any]]:
        """
        Retrieve top-k docs from ChromaDB with cosine similarity.
        """
        results = self.collection.query(
            query_texts=[query],
            n_results=k,
            include=["distances", "metadatas", "documents"],
        )

        docs = []
        for i in range(len(results["ids"][0])):
            docs.append(
                {
                    "document": {
                        "chunk_id": results["ids"][0][i],
                        "text": results["documents"][0][i],
                        **(results["metadatas"][0][i] or {}),
                    },
                    "cosine_score": 1 - results["distances"][0][i],
                }
            )
        return docs

    async def generate_answer(self, query: str) -> Dict[str, Any]:
        """
        Simple RAG: retrieve context from Chroma + hit LLM (Groq or other).
        """
        context_docs = self.retrieve(query, k=5)
        context_text = "\n\n".join([d["document"]["text"] for d in context_docs])

        system_prompt = (
            "You are an HR policy assistant. Answer using ONLY the provided context. "
            "If the answer is not in the context, say you don't know."
        )

        # Example: Groq's OpenAI-compatible /chat/completions API. [web:76][web:79]
        headers = {"Authorization": f"Bearer {GROQ_API_KEY}"}
        payload = {
            "model": LLM_MODEL,
            "messages": [
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": f"Context:\n{context_text}\n\nQuestion: {query}",
                },
            ],
            "temperature": 0.1,
        }

        async with httpx.AsyncClient(timeout=40) as client:
            resp = await client.post(
                "https://api.groq.com/openai/v1/chat/completions", json=payload, headers=headers
            )
            resp.raise_for_status()
            data = resp.json()

        answer = data["choices"][0]["message"]["content"].strip()

        return {
            "answer": answer,
            "results": context_docs,
            "from_cache": False,
            "error": False,
        }
