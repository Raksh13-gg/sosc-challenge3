from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import asyncio

# Use explicit relative imports so the package resolves when launched via uvicorn
from .ingestion import ensure_index
from .rag_pipeline import RAGPipeline
from .cache_manager import CacheManager
from .config import GROQ_API_KEY

app = FastAPI(title="HR RAG Chatbot API")
GREETINGS = {"hi", "hello", "hey", "yo", "hola"}
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

class QueryRequest(BaseModel):
    question: str

class QueryResponse(BaseModel):
    answer: str
    from_cache: bool
    error: bool = False
    results: list | None = None


cache = CacheManager()
rag_pipeline: RAGPipeline | None = None


@app.on_event("startup")
async def startup_event():
    global rag_pipeline
    if not GROQ_API_KEY:
        print("⚠️ GROQ_API_KEY not set; LLM requests will fail.")
    # Build doc index + chroma if not present.
    await asyncio.to_thread(ensure_index)
    rag_pipeline = RAGPipeline()


@app.post("/query", response_model=QueryResponse)
async def query_hr_chatbot(request: QueryRequest):
    if rag_pipeline is None:
        raise HTTPException(status_code=500, detail="RAG pipeline not initialised")
    q_norm = request.question.strip().lower()

   
        
    if q_norm in GREETINGS:
        return QueryResponse(
            answer="Hi! Ask me anything about your HR policies.",
            from_cache=True,  # or False, up to you
            error=False,
            results=[],
        )

    # 1) Check cache
    cached = cache.get(request.question)
    if cached:
        resp = cached["response"]
        return QueryResponse(
            answer=resp["answer"],
            from_cache=True,
            error=resp.get("error", False),
            results=resp.get("results", []),
        )

    # 2) Query RAG
    try:
        result = await rag_pipeline.generate_answer(request.question)
    except Exception as e:
        return QueryResponse(
            answer=f"Error generating answer: {str(e)}",
            from_cache=False,
            error=True,
            results=[],
        )

    # 3) Append to cache.json with full structure (including context chunks)
    cache.append(request.question, result)

    return QueryResponse(
        answer=result["answer"],
        from_cache=False,
        error=result.get("error", False),
        results=result.get("results", []),
    )


@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": "HR RAG Chatbot"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
