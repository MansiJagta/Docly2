# 📄 Docly: Offline PDF Analyzer

Docly is a privacy-first desktop app that lets you summarize and chat with your PDFs **entirely offline**. Nothing leaves your machine: parsing, embeddings, retrieval and the LLM all run locally.

It uses a self-correcting agentic workflow built with LangGraph, so summaries and answers are checked before they reach you, which cuts down hallucinations.

![Tauri](https://img.shields.io/badge/Tauri-24C8DB?style=flat&logo=tauri&logoColor=white)
![React](https://img.shields.io/badge/React-20232A?style=flat&logo=react&logoColor=61DAFB)
![TailwindCSS](https://img.shields.io/badge/Tailwind_CSS-38B2AC?style=flat&logo=tailwind-css&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat&logo=fastapi&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-07405E?style=flat&logo=sqlite&logoColor=white)
![Ollama](https://img.shields.io/badge/Ollama-000000?style=flat&logo=ollama&logoColor=white)

---

## ✨ Features

- 🔒 **Fully offline and private.** Local LLM through Ollama (Qwen 2.5 1.5B), no cloud calls.
- 🧠 **Self-correcting summaries.** Qwen verifies its own summary and retries up to 3 times if accuracy is below 85%.
- 🎭 **Persona-based summaries.** The same PDF can be summarized differently depending on the persona you pick.
- 🔍 **Smart parsing.** PyMuPDF first, with automatic fallback to Tesseract OCR when text extraction quality is low.
- 🗂️ **PDF type detection.** The summary prompt adapts to the type of document.
- ⚡ **Hash-based deduplication.** Uploading the same PDF again returns the stored summary instead of reprocessing it.
- 💬 **Grounded Q&A (RAG).** E5 embeddings + FAISS retrieval with dynamic top-K.
- 🛑 **Out-of-scope guard.** If a question's cosine similarity is below 0.45, Docly says the question is not related to the uploaded docs instead of guessing.
- 🪶 **Lightweight.** Desktop app built with Tauri, around 1 GB footprint.

---

## 🛠️ Tech Stack

| Layer | Technology |
|---|---|
| Frontend | React, Tailwind CSS |
| Desktop shell | Tauri |
| Backend | FastAPI (Python) |
| Agent workflows | LangGraph |
| LLM | Ollama, Qwen 2.5 1.5B |
| Embeddings | E5 (e5-base-v2) |
| Vector search | FAISS (cosine similarity) |
| PDF parsing | PyMuPDF, Tesseract OCR (fallback) |
| Database | SQLite |

---

## 🏗️ Architecture

### Overall Pipeline

When a PDF is uploaded with a persona, Docly hashes it first. If the same PDF with the same persona was already processed, the stored summary is returned right away. Otherwise the PDF goes through the Summary LangGraph, gets chunked and embedded, and is stored in FAISS so questions can be answered later.

```mermaid
flowchart TD
    A([📄 PDF + Persona]):::input --> B["SHA-256 hash of PDF"]:::process
    B --> C{"Hash already in DB?"}:::decision

    C -- Yes --> D{"Summary exists for this persona?"}:::decision
    D -- Yes --> E["Return existing summary<br/>No need to re-embed"]:::output
    D -- No --> G

    C -- No --> F["Store hash + persona"]:::store
    F --> G["Summary LangGraph"]:::process

    G --> H["PyMuPDF extracts text"]:::process
    H --> I["Qwen: accuracy test<br/>on extracted text + PDF"]:::llm
    I --> J{"Accuracy above threshold?"}:::decision
    J -- Yes --> K["Use PyMuPDF text"]:::process
    J -- No --> L["Use Tesseract OCR text"]:::fail
    K --> M["Identify type of PDF"]:::process
    L --> M
    M --> N["Generate and verify summary"]:::llm

    N --> O["Chunking + E5 embeddings"]:::process
    O --> P[("FAISS index<br/>chunk vectors")]:::store

    Q([❓ User question]):::input --> R["Question to E5 embedding"]:::process
    R --> S["Cosine similarity"]:::process
    P --> S
    S --> T["Top K chunks - dynamic K"]:::process
    T --> U["Chunk text + question text"]:::process
    U --> V["Qwen + dynamic system prompt"]:::llm
    V --> W([✅ Answer]):::output

    classDef input fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#1e3a8a
    classDef process fill:#ede9fe,stroke:#7c3aed,stroke-width:2px,color:#4c1d95
    classDef decision fill:#fef3c7,stroke:#d97706,stroke-width:2px,color:#78350f
    classDef llm fill:#fce7f3,stroke:#db2777,stroke-width:2px,color:#831843
    classDef store fill:#dcfce7,stroke:#16a34a,stroke-width:2px,color:#14532d
    classDef output fill:#ccfbf1,stroke:#0d9488,stroke-width:2px,color:#134e4a
    classDef fail fill:#fee2e2,stroke:#dc2626,stroke-width:2px,color:#7f1d1d
```

**Color key:** 🔵 input · 🟣 processing · 🟡 decision · 🩷 LLM call · 🟢 storage · 🟩 output · 🔴 fallback / rejection

### Summary LangGraph

The summary workflow parses the PDF, checks the extraction quality, picks the best text source, then builds the summary from three prompts: a generalized system prompt, a persona prompt and a PDF-type prompt. Qwen then verifies its own summary. If accuracy is under 85%, it regenerates, up to a maximum of 3 retry loops, and returns the best output.

```mermaid
flowchart TD
    A([🚀 Start]):::input --> B["Parser: PyMuPDF"]:::process
    B --> C["Qwen: accuracy test on text + PDF<br/>also identifies type of PDF"]:::llm
    C --> D{"Accuracy 85% or more?"}:::decision
    D -- Yes --> E["Use PyMuPDF text"]:::process
    D -- No --> F["Use Tesseract text"]:::fail
    E --> P1["Generalized system prompt"]:::process
    E --> P2["Persona prompt"]:::process
    E --> P3["Type-of-PDF prompt"]:::process
    F --> P1
    F --> P2
    F --> P3
    P1 --> H["Qwen: generate summary"]:::llm
    P2 --> H
    P3 --> H
    H --> I["📝 Summary"]:::output
    I --> J["Qwen checks summary accuracy"]:::llm
    J --> K{"Accuracy 85% or more?"}:::decision
    K -- Yes --> M([🏁 End]):::input
    K -- "No, retries left" --> H
    K -- "No, 3 loops used" --> L["Return best output so far"]:::fail
    L --> M

    classDef input fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#1e3a8a
    classDef process fill:#ede9fe,stroke:#7c3aed,stroke-width:2px,color:#4c1d95
    classDef decision fill:#fef3c7,stroke:#d97706,stroke-width:2px,color:#78350f
    classDef llm fill:#fce7f3,stroke:#db2777,stroke-width:2px,color:#831843
    classDef output fill:#ccfbf1,stroke:#0d9488,stroke-width:2px,color:#134e4a
    classDef fail fill:#fee2e2,stroke:#dc2626,stroke-width:2px,color:#7f1d1d
```

### QnA LangGraph

For questions, Docly retrieves the top-K most similar chunks from FAISS using cosine similarity. K is dynamic. If the best similarity score is not above 0.45, Docly replies that the question is not related to the uploaded documents. Otherwise the chunks, the question and a dynamic system prompt go to Qwen to produce the answer.

```mermaid
flowchart TD
    A([🚀 Start]):::input --> B["Chunks"]:::process
    B --> C["Semantic search<br/>cosine similarity"]:::process
    C --> D["Top K - dynamic K"]:::process
    D --> E[("FAISS top-K<br/>chunk retrieval")]:::store
    E --> F{"Cosine score above 0.45?"}:::decision
    F -- No --> G["Reply: question is not related<br/>to the uploaded docs"]:::fail
    F -- Yes --> H["Chunk text + question<br/>+ dynamic system prompt"]:::process
    H --> I["Qwen"]:::llm
    I --> J["Answer"]:::output
    G --> K([🏁 End]):::input
    J --> K

    classDef input fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#1e3a8a
    classDef process fill:#ede9fe,stroke:#7c3aed,stroke-width:2px,color:#4c1d95
    classDef decision fill:#fef3c7,stroke:#d97706,stroke-width:2px,color:#78350f
    classDef llm fill:#fce7f3,stroke:#db2777,stroke-width:2px,color:#831843
    classDef store fill:#dcfce7,stroke:#16a34a,stroke-width:2px,color:#14532d
    classDef output fill:#ccfbf1,stroke:#0d9488,stroke-width:2px,color:#134e4a
    classDef fail fill:#fee2e2,stroke:#dc2626,stroke-width:2px,color:#7f1d1d
```

### Database Schema

SQLite stores document metadata, summaries and embedding references. The actual vectors live in the FAISS index.

```mermaid
erDiagram
    PROFILE ||--o{ DOCUMENT : owns
    DOCUMENT ||--o{ SUMMARY : has
    DOCUMENT ||--o{ EMBEDDING : has

    PROFILE {
        string id PK
        string doc_id
    }
    DOCUMENT {
        string id PK
        string profile_id FK
        string filename
        string path
        float size_kb
        int num_pages
        string hash
        string status
        string workspace_id
        string content_summary_id
        datetime upload_timestamp
    }
    SUMMARY {
        string id PK
        string doc_id FK
        string persona
        string summary_text
        datetime generated_at
    }
    EMBEDDING {
        string id PK
        string doc_id FK
        int chunk_text_index
        string chunk_text
        string embedding_id
    }
```

---

## 🚀 Getting Started

### Prerequisites

- [Node.js](https://nodejs.org/) and npm
- [Python 3.10+](https://www.python.org/)
- [Ollama](https://ollama.com/)
- [Tesseract OCR](https://github.com/tesseract-ocr/tesseract) (used as the fallback parser)

### 1. Clone the repo

```bash
git clone https://github.com/<your-username>/<your-repo>.git
cd <your-repo>
```

### 2. Pull the local model

```bash
ollama pull qwen2.5:1.5b
```

### 3. Start the backend

```bash
cd backend
pip install -r requirements.txt
uvicorn main:app --reload
```

### 4. Start the desktop app

```bash
cd frontend
npm install
npm run tauri dev
```

> Adjust folder names and commands above to match your actual project structure.

---

## 📖 How to Use

1. Open Docly and upload a PDF.
2. Pick a persona for the summary.
3. Read the generated summary. Re-uploading the same PDF returns the saved summary instantly.
4. Ask questions about the document in the chat. Answers come only from your uploaded PDFs.

---

## 🔐 Privacy

Docly runs fully on your device. The LLM, embeddings, vector index and database are all local, and your documents are never sent to any external server.

---

## 🗺️ Roadmap

- [ ] Multi-document Q&A across a whole workspace
- [ ] Support for larger local models
- [ ] Export summaries to Markdown / PDF
- [ ] Citations showing which page an answer came from

---

## 🤝 Contributing

Contributions, issues and feature requests are welcome. Feel free to open an issue or submit a pull request.

---

## 📬 Contact

Built by **Sneha**. Feel free to reach out with feedback or ideas.

- GitHub: [@your-username](https://github.com/your-username)
- LinkedIn: [your-profile](https://linkedin.com/in/your-profile)
