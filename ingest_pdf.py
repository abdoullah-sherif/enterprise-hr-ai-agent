
from pathlib import Path
from pypdf import PdfReader
import chromadb

BASE_DIR = Path(__file__).parent
pdf_path = BASE_DIR / "HR_Policy_Demo.pdf"

reader = PdfReader(pdf_path)

CHUNK_SIZE = 100   # Words per chunk
OVERLAP = 20       # Repeated words

documents = []
metadatas = []
ids = []

for page_number, page in enumerate(reader.pages, start=1):

    text = page.extract_text() or ""
    words = text.split()

    step = CHUNK_SIZE - OVERLAP

    for chunk_number, start in enumerate(
        range(0, len(words), step), start=1
    ):
        chunk = " ".join(
            words[start:start + CHUNK_SIZE]
        )

        if not chunk.strip():
            continue

        documents.append(chunk)

        metadatas.append({
            "source": pdf_path.name,
            "page": page_number,
            "chunk": chunk_number
        })

        ids.append(
            f"page_{page_number}_chunk_{chunk_number}"
        )

# Store the chunks
client = chromadb.PersistentClient(
    path=str(BASE_DIR / "chroma_data")
)

collection = client.get_or_create_collection(
    name="hr_pdf_policies"
)

collection.upsert(
    ids=ids,
    documents=documents,
    metadatas=metadatas
)

print("PDF Pages:", len(reader.pages))
print("Chunks Stored:", len(documents))

# Test retrieval
results = collection.query(
    query_texts=[
        "How many unused annual leave days can I carry over?"
    ],
    n_results=1,
    include=["documents", "metadatas", "distances"]
)

print("MATCH:", results["documents"][0][0])
print("SOURCE:", results["metadatas"][0][0])
print("DISTANCE:", results["distances"][0][0])
