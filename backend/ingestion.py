import os

# CRITICAL: Set these BEFORE any imports
os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"
os.environ["HF_HUB_DISABLE_SYMLINKS"] = "1"

from pathlib import Path
from typing import List, Dict

from docling.document_converter import DocumentConverter
from langchain_text_splitters import RecursiveCharacterTextSplitter
import chromadb

from .config import PDF_PATH, MARKDOWN_DIR, MARKDOWN_FILE, CHROMA_DIR, CHROMA_COLLECTION_NAME


def pdf_to_markdown(pdf_path: Path, markdown_path: Path) -> str:
    print(f"Found PDF at {pdf_path}")
    converter = DocumentConverter()
    result = converter.convert(str(pdf_path))
    
    markdown_text = result.document.export_to_markdown()
    markdown_path.parent.mkdir(parents=True, exist_ok=True)
    markdown_path.write_text(markdown_text, encoding="utf-8")
    return markdown_text


def markdown_to_chunks(markdown_text: str) -> list[dict]:
    """Simple splitter: chunk the markdown."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=200,
        separators=["\n\n", "\n", " ", ""],
    )

    pieces = splitter.split_text(markdown_text)

    chunks: list[dict] = []
    for i, text in enumerate(pieces):
        chunks.append({
            "id": f"chunk-{i}",
            "text": text,
            "metadata": {
                "source": "hr_policy.pdf",
                "chunk_index": i,
            },
        })

    print(f"Created {len(chunks)} chunks from markdown.")
    return chunks


def build_chroma_index(chunks: List[Dict]):
    CHROMA_DIR.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(CHROMA_DIR))

    collection = client.get_or_create_collection(
        name=CHROMA_COLLECTION_NAME,
        metadata={"description": "HR policy knowledge base"},
    )

    existing = collection.count()
    if existing > 0:
        # Get all IDs and delete them
        all_items = collection.get()
        if all_items['ids']:
            collection.delete(ids=all_items['ids'])
            print(f"🗑️ Deleted {len(all_items['ids'])} existing items from ChromaDB")

    if not chunks:
        print("⚠️ No chunks generated from markdown. Skipping Chroma add().")
        return collection

    ids = [c["id"] for c in chunks]
    documents = [c["text"] for c in chunks]
    metadatas = [c["metadata"] for c in chunks]

    collection.add(ids=ids, documents=documents, metadatas=metadatas)
    print(f"✅ Added {len(chunks)} chunks to ChromaDB")
    return collection


def ensure_index():
    """Ensure markdown + Chroma index exist. Call once on startup."""
    if not PDF_PATH.exists():
        raise FileNotFoundError(f"PDF not found at {PDF_PATH}")
    print(f"Found PDF at {PDF_PATH}")

    # Always re-create markdown file
    if MARKDOWN_FILE.exists():
        print(f"Markdown file exists, deleting: {MARKDOWN_FILE}")
        MARKDOWN_FILE.unlink()

    print("Converting PDF to markdown...")
    markdown_text = pdf_to_markdown(PDF_PATH, MARKDOWN_FILE)

    # Now build chunks and index as usual
    print(f"Markdown length: {len(markdown_text)}")
    chunks = markdown_to_chunks(markdown_text)
    print(f"Created {len(chunks)} chunks from markdown.")
    build_chroma_index(chunks)
    print("✅ Index ready!")