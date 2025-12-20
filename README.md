# HR Policy RAG Chatbot

A **Retrieval-Augmented Generation (RAG)** system that answers HR policy questions from a PDF using:

- **Docling** for high‑quality PDF → Markdown conversion (preserves headings & tables).
- **ChromaDB** as a persistent vector database for semantic search.
- **FastAPI** as the backend API server.
- **Streamlit** as the chat UI frontend.

The app runs as two separate processes:

- **Backend** – loads the HR PDF, converts it to markdown, chunks it, stores it in ChromaDB, and exposes a `/query` endpoint.
- **Frontend** – Streamlit chat interface that calls the backend and shows answers, plus cache status.

---

## Features

### Docling-based ingestion

- Converts the HR policy PDF into **structured markdown** while keeping headings and tables intact.
- This structure is very LLM‑friendly and helps reduce hallucinations because sections and tables are clear.

### Smart chunking

- Uses **heading‑aware splitting** (based on markdown headers like `#`, `##`, `###`).
- Within each section, creates overlapping chunks (e.g. ~1000 characters with 200 character overlap) so long HR rules remain coherent.

### ChromaDB vector store

- Stores all chunk embeddings in a **persistent collection** on disk.
- You **don’t need to rebuild the index** every time the app restarts.

### RAG pipeline

- Retrieves **top‑k relevant chunks** from ChromaDB for each query.
- Sends those chunks as **context** into an LLM (e.g. Groq LLaMA model) to generate grounded answers.

### JSON cache (`cache.json`)

- Every query and its full response (including retrieved chunks) is appended to a `cache.json` file.
- If the same question is asked again, the answer is served from cache instantly (no new LLM call).

### Streamlit chat UI

- Clean chat interface with user and assistant messages.
- Shows a "served from cache" indicator when an answer comes from the cache.
- Optional context viewer so you can inspect which document chunks were used.

---

## Project Structure

```
hr-rag-bot/
├─ backend/
│ ├─ main.py # FastAPI app (RAG + cache + HTTP API)
│ ├─ ingestion.py # Docling → markdown → chunks → ChromaDB indexing
│ ├─ rag_pipeline.py # Retrieval + LLM answer generation
│ ├─ cache_manager.py # JSON cache handling (cache.json)
│ ├─ config.py # Paths, environment config, model names, keys
│ ├─ requirements.txt # Backend dependencies
│ └─ data/
│ ├─ hr_policy.pdf # Source HR policy PDF (you provide)
│ ├─ markdown/
│ │ ├─ hr_policy.md # Docling‑generated markdown
│ │ └─ sections/ # (Optional) extra markdown splits if you add them
│ └─ chroma/ # ChromaDB persisted collection (vector store)
│
└─ frontend/
├─ app.py # Streamlit chat UI
├─ config.py # Backend URL configuration
├─ requirements.txt # Frontend dependencies
```

---

## File-by-File Explanation (Backend)

### `backend/main.py`

**Role:** Entry point for the backend HTTP API.

Main responsibilities:

- Create and configure the **FastAPI** app:
  - Set up CORS so the Streamlit frontend can call it.
  - Define the `/query` endpoint and `/health` endpoint.
- On startup:
  - Ensure the PDF is ingested and indexed (calls into `ingestion.py` once).
  - Initialize the RAG pipeline (`rag_pipeline.py`) and cache manager (`cache_manager.py`).
- On `POST /query`:
  - Accepts JSON: `{ "question": "..." }`.
  - Checks the **cache** first:
    - If answer exists for that question, return it with `from_cache: true`.
  - If not cached:
    - Calls RAG pipeline to get answer and retrieved chunks.
    - Appends this result to `cache.json`.
    - Returns JSON with `answer`, `from_cache: false`, `results`, `error` flag.

Think of `main.py` as the **API wrapper** around your RAG logic.

---

### `backend/ingestion.py`

**Role:** One-time (or occasional) ingestion and indexing of your HR policy PDF.

Steps performed:

1. **PDF → Markdown**

   - Uses **Docling** to convert `data/hr_policy.pdf` into `data/markdown/hr_policy.md`.
   - Docling preserves:
     - Section headings as `#`, `##`, `###`.
     - Tables as markdown tables.
   - This gives a clean, structured text representation of the HR policy.

2. **Markdown → Chunks**

   - Splits the markdown using:
     - A **header‑aware splitter** that groups text by headings.
     - A **recursive text splitter** that breaks each section into ~1000 character chunks with overlap (e.g. 200 characters).
   - Each chunk has:
     - `id` (e.g. `"chunk-1"`)
     - `text` (chunk content)
     - `metadata` (e.g. `header_1`, `header_2`, `source`)

3. **Chunks → ChromaDB**
   - Connects to a **Persistent ChromaDB** client in `data/chroma/`.
   - Creates or loads the collection (e.g. `"hr_policies"`).
   - Clears the collection (for a fresh rebuild) and **adds all chunks**:
     - `ids` → chunk IDs
     - `documents` → chunk texts
     - `metadatas` → metadata per chunk

`ensure_index()` is typically called during app startup; it checks if the markdown exists, converts if needed, and then ensures Chroma is built.

---

### `backend/rag_pipeline.py`

**Role:** Core RAG logic – retrieval and answer generation.

Two main responsibilities:

1. **Retrieval**:

   - Uses the same Persistent ChromaDB collection as in ingestion.
   - `retrieve(query, k=5)`:
     - Embeds the **query** text via Chroma’s embedding function (or custom embedding, depending on configuration).
     - Executes a similarity search for top‑k chunks.
     - Returns a list of objects like:
       ```
       {
         "document": {
           "chunk_id": "chunk-1",
           "text": "...",
           "header_1": "...",
           "header_2": "...",
           "source": "hr_policy.pdf"
         },
         "cosine_score": 0.42
       }
       ```

2. **Generation**:

   - `generate_answer(query)`:
     - Calls `retrieve` to get context chunks.
     - Concatenates their texts into a **context string**.
     - Builds a **prompt**:
       - System prompt: “You are an HR policy assistant. Only answer using the provided context…”
       - User message: includes context + original question.
     - Sends this to an LLM (e.g. Groq’s LLaMA endpoint) using `httpx`.
     - Parses the LLM’s response into a final answer string.
     - Returns a dict:
       ```
       {
         "answer": "...",
         "results": [...retrieved chunks...],
         "from_cache": false,
         "error": false
       }
       ```

`rag_pipeline.py` is the **brain**: it decides which chunks to use and how to ask the LLM.

---

### `backend/cache_manager.py`

**Role:** Manage `cache.json` file.

What it does:

- Ensures `data/cache.json` exists (creates an empty `{}` file if not).
- Provides:
  - `get(query)`:
    - Normalizes the query by trimming and lowercasing.
    - Computes an **MD5 hash** of the normalized query to use as key.
    - Loads JSON, returns the cached entry if present.
  - `append(query, response_payload)`:
    - Uses the same normalized MD5 key.
    - Writes:
      ```
      {
        "timestamp": <unix_time>,
        "response": { ...full response payload... }
      }
      ```
    - Saves back to `cache.json`.

Why MD5?

- Ensures fixed‑length keys, avoids storing raw question text as keys, and is case‑insensitive for lookups (because `.lower()` is used).

---

### `backend/config.py`

**Role:** Central place for configuration.

Typical fields:

- Base directories:
  - `BASE_DIR`, `DATA_DIR`, etc.
- File paths:
  - `PDF_PATH` → `data/hr_policy.pdf`
  - `MARKDOWN_FILE` → `data/markdown/hr_policy.md`
  - `CHROMA_DIR` → `data/chroma/`
  - `CACHE_FILE` → `data/cache.json`
- Chroma collection name:
  - `CHROMA_COLLECTION_NAME = "hr_policies"`
- LLM config:
  - `GROQ_API_KEY` from `.env`
  - `LLM_MODEL` with a default like `"llama-3.1-8b-instant"`

This file keeps paths and model names out of your logic code.

---

### `backend/requirements.txt`

Lists all Python packages required for the backend, typically including:

- `fastapi`, `uvicorn[standard]`
- `python-dotenv`
- `chromadb`
- `docling`
- `langchain`, `langchain-text-splitters`
- `httpx`

Install them in your backend virtual environment.

---

### `backend/data/` Folder

- `hr_policy.pdf` – your HR policy document (you supply this).
- `markdown/hr_policy.md` – generated by Docling, used as canonical structured text.
- `markdown/sections/` – optional; you can place additional manually split markdown files if needed.
- `chroma/` – folder where ChromaDB stores its persistent vector index.
- `cache.json` – query/response cache file.

---

## File-by-File Explanation (Frontend)

### `frontend/app.py`

**Role:** Streamlit chat UI.

Key responsibilities:

- **Page setup**:
  - Title, layout, and optional custom CSS.
- **Chat state**:
  - Uses `st.session_state.messages` to store chat history so messages persist across reruns.
- **Display messages**:
  - Loops through stored messages, rendering them as `user` or `assistant` chat bubbles.
- **Input & request**:
  - Uses `st.chat_input()` for the message box at the bottom.
  - When user sends a message:
    - Adds it to session state.
    - Shows a spinner “Searching HR policies…”.
    - Calls `send_query(question)` which:
      - Sends `POST` request to backend `/query`.
      - Returns JSON with `answer`, `from_cache`, `results`.
- **Showing response**:
  - Renders assistant message with answer text.
  - If `from_cache` is `true`, shows caption “✅ Response served from cache”.
  - Optionally uses an expander to show retrieved context chunks.

This file is your **full UI**, and all backend interaction is abstracted behind `send_query`.

---

### `frontend/config.py`

**Role:** Backend URL configuration.

- Typically contains:

```
BACKEND_URL = "http://localhost:8000"
```

- If you deploy backend elsewhere (e.g. `https://api.example.com`), update this value.

---

### `frontend/requirements.txt`

Lists frontend dependencies, typically:

- `streamlit`
- `requests`

Install them in the frontend virtual environment.

---

## Prerequisites

- **Python**: 3.10+ (recommended).
- **C++ build toolchain**: needed on some OSes for dependencies that compile native extensions.
- **LLM API key**: e.g. `GROQ_API_KEY` for an OpenAI-compatible chat completion endpoint.
- **HR policy PDF file**: place it as `backend/data/hr_policy.pdf`.

---

## Backend Setup (Step-by-Step)

### 1. Create and activate a virtual environment

From the project root:

```
cd backend

Create venv (Linux/Mac)
python -m venv .venv
source .venv/bin/activate

On Windows (PowerShell)
python -m venv .venv
.venv\Scripts\Activate.ps1
```

### 2. Install dependencies

```
pip install --upgrade pip
pip install -r requirements.txt
```

### 3. Configure environment variables

Create a `.env` file in `backend/`:

```
cd backend
touch .env
```

Add:

```
GROQ_API_KEY=YOUR_GROQ_KEY_HERE
LLM_MODEL=llama-3.1-8b-instant
```

- `GROQ_API_KEY`: your LLM provider key.
- `LLM_MODEL`: name of model (you can change it to a supported one).

### 4. Add your PDF

Place your HR policy file at:

backend/data/hr_policy.pdf

### 5. Run the backend

```
cd backend
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

On **first run**:

- If `data/markdown/hr_policy.md` does not exist:
  - Docling converts `hr_policy.pdf` to markdown and writes `hr_policy.md`.
- Markdown is **chunked** using a header-aware splitter and stored in ChromaDB (`data/chroma/`).
- The `/query` endpoint becomes ready.

Test health:

curl http://localhost:8000/health

→ {"status":"healthy","service":"HR RAG Chatbot"}

---

## Frontend Setup (Streamlit)

### 1. Create and activate a virtual environment

In another terminal:

```
cd frontend

Create venv (Linux/Mac)
python -m venv .venv
source .venv/bin/activate

On Windows:
python -m venv .venv
.venv\Scripts\Activate.ps1

```

### 2. Install dependencies

```
pip install --upgrade pip
pip install -r requirements.txt
```

Expected libraries:

- `streamlit` – for the UI.
- `requests` – for HTTP calls to the backend.

### 3. Configure backend URL

Open `frontend/config.py` and set:

```
BACKEND_URL = "http://localhost:8000"
```

Change the URL if your backend runs elsewhere.

### 4. Run the Streamlit app

```
cd frontend
streamlit run app.py
```

Open the URL Streamlit prints in the terminal (often `http://localhost:8501`).

You should see:

- A centered title: **“HR Policy Chatbot 🤖”**
- A chat input box at the bottom.
- Chat bubbles for user and assistant messages.

---

## Using the App

1. Make sure **backend** is running on port `8000`.
2. Make sure **frontend** is running (Streamlit page open in browser).
3. Ask questions like:

   - “What is the leave policy?”
   - “How many maternity leave days are allowed?”
   - “What is the notice period for resignation?”

4. For each query:

   - Frontend sends:
     ```
     { "question": "..." }
     ```
     to `POST /query`.
   - Backend:
     1. Looks in `cache.json` for a previously cached response for this question.
     2. If found:
        - Returns cached answer with `from_cache: true`.
     3. If not found:
        - Runs retrieval on ChromaDB to get top‑k chunks.
        - Calls the LLM with these chunks as context.
        - Returns `answer` + `results` (context chunks).
        - Appends the whole response to `cache.json`.

5. In UI you’ll see:

   - Assistant’s answer.
   - `✅ Response served from cache` when a response is reused.
   - Optionally: an expander showing retrieved chunks (section headings + text).

---

## Cache Design (`cache.json`)

**Location:**

backend/data/cache.json

text

**Structure:**

{
"1072024375234c34680996a16aef1531": {
"timestamp": 1758963336.6433687,
"response": {
"query": "What is leave policy?",
"answer": "...",
"results": [
{
"document": {
"chunk_id": "chunk-1",
"text": "LEAVE POLICY ...",
"header_1": "Section 1",
"header_2": "Leave Policy"
},
"cosine_score": 0.35
}
],
"from_cache": false,
"error": false
}
}
}

text

**Key points:**

- Top‑level key: **MD5 of `query.lower()`**
  - So `"What is leave policy?"` and `"what is leave policy?"` share the same entry.
- `timestamp`: when the response was first generated.
- `response.results`: full list of chunks plus similarity scores (useful for debugging and evaluation).
- You can delete `cache.json` to clear history; it will be recreated automatically.

---

## RAG Pipeline – Design Decisions (High Level)

### 1. Why Docling + Markdown?

- Docling keeps **headings and tables** in the output, which is exactly what HR policy documents rely on.
- Markdown format is:
  - Human‑readable (easy to inspect).
  - Ideal for chunking by headings and feeding to LLMs.
- Compared to raw PDF text:
  - Section boundaries and tables are much clearer, so your RAG context is more accurate.

### 2. Chunking Strategy

- **Stage 1**: `MarkdownHeaderTextSplitter`

  - Splits by markdown headings (`#`, `##`, `###`).
  - Keeps metadata like `Header_1`, `Header_2` for each block.

- **Stage 2**: `RecursiveCharacterTextSplitter`
  - Cuts each block into ~1000 character chunks with ~200 character overlap.
  - Overlap ensures a rule is not cut in a way that makes it ambiguous for the model.

This combination keeps HR rules grouped and reduces the chances of missing conditions or context.

### 3. Why ChromaDB?

- Embedded, **persistent** vector database.
- Easy API for:
  - Adding chunks with IDs and metadata.
  - Querying with a text question to get the most similar chunks.
- No need for a separate DB for metadata; Chroma stores it together with vectors.

### 4. Why Separate Backend and Frontend?

- **Backend** (FastAPI):

  - Can be deployed as a standalone RAG service.
  - Easy to integrate with other UIs or tools beyond Streamlit.

- **Frontend** (Streamlit):
  - Focuses solely on user experience and presentation.
  - Can be redesigned or replaced without touching RAG internals.

This separation makes the system more modular and easier to scale.

---

## Extending the System

Ideas for future improvements:

- **Multi‑PDF support**: Ingest multiple policy PDFs (e.g. code of conduct, IT policy) and tag chunks with `policy_type`.
- **Source citations**: Show which section and heading each answer came from, including page numbers (if tracked).
- **Admin ingestion UI**: A small admin panel to upload new PDFs and trigger re‑indexing.
- **Evaluation & logging**: Use evaluation tools or your own scripts to measure answer quality and tune chunking / prompts.

---

## Troubleshooting

- **Backend cannot find PDF**

  - Confirm `backend/data/hr_policy.pdf` path and file name.

- **ChromaDB errors**

  - Delete the `backend/data/chroma/` folder and restart backend to rebuild the index.

- **LLM request errors**

  - Check:
    - `GROQ_API_KEY` exists and is correct in `.env`.
    - `LLM_MODEL` is supported.
    - Your machine has internet connection and can reach the LLM endpoint.

- **Streamlit cannot reach backend**
  - Confirm:
    - Backend is running at `http://localhost:8000`.
    - `frontend/config.py` has `BACKEND_URL` pointing to that URL.
    - No firewall or proxy is blocking local requests.

---
