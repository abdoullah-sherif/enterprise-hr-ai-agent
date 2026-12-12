
# Enterprise HR AI Agent

An AI-powered HR assistant built with Python, FastAPI,
LangGraph, Google Gemini, and ChromaDB.

## Overview

The assistant supports two main use cases:

1. Retrieve an employee's leave balance securely.
2. Answer HR policy questions using Retrieval-Augmented
   Generation (RAG) with citations from a demo PDF.

## Architecture

```mermaid
flowchart TD
    A[User Request] --> B[FastAPI]
    B --> C[JWT Authentication]
    C --> D[LangGraph Router]
    D --> E{Intent?}
    E -->|Leave Balance| F[Employee REST API]
    E -->|HR Policy| G[RAG Pipeline]
    G --> H[ChromaDB]
    H --> I[Google Gemini]
    F --> J[Final Response]
    I --> J
```

## Tech Stack

- Python & FastAPI
- Google Gemini
- LangGraph
- ChromaDB & Embeddings
- JWT Authentication and Authorization
- Docker & Docker Compose
- Evaluation and Application Logging

## Main API Endpoints

| Method | Endpoint | Purpose |
|--------|----------|---------|
| POST | /ai/agent | Main AI Agent |
| POST | /ai/ask-policy | HR Policy RAG |
| GET | /employees/{employee_id}/leave-balance | Leave Balance |

## Run with Docker

Prerequisites:
- Docker Desktop
- Google Gemini API Key
- JWT signing secret

Configure GEMINI_API_KEY and HR_JWT_SECRET as
environment variables.

Build the image:

```powershell
docker build -t hr-ai-agent:day9 .
```

Start the application:

```powershell
docker compose up -d
```

API documentation:

http://127.0.0.1:8001/docs

Note: The agent requires a valid employee JWT.

## Security

- JWT signature and expiration validation
- Employee-level authorization for leave balance
- Server-controlled tool execution
- Prompt injection testing

## Evaluation

The demo evaluation covers:

- Correct employee balance retrieval
- HR policy retrieval with PDF sources
- Rejection of unauthorized employee access

## Disclaimer

This project uses fictional HR policies and demo data.
It is a portfolio project, not a production HR system.



## Testing the AI Agent

This project includes a demo JWT generator for local testing.

The generator creates a 30-minute token for employee 101.

Use the same HR_JWT_SECRET that was configured
when starting the Docker container.

### Generate a test token

```powershell
$env:HR_TEST_TOKEN = (python create_test_token.py).Trim()
```

### Test employee leave balance

```powershell
curl.exe -i "http://127.0.0.1:8001/employees/101/leave-balance" `
  -H "Authorization: Bearer $env:HR_TEST_TOKEN"
```

Expected leave balance: 12 days.

### Test the AI Agent

```powershell
'{"question":"Can I carry over 10 unused annual leave days?"}' |
  Set-Content agent-test.json -Encoding ascii

curl.exe -i "http://127.0.0.1:8001/ai/agent" `
  -H "Authorization: Bearer $env:HR_TEST_TOKEN" `
  -H "Content-Type: application/json" `
  --data-binary "@agent-test.json"
```

Expected behavior:
- LangGraph selects the policy route.
- RAG retrieves the HR policy from ChromaDB.
- Gemini explains that up to 5 days can be carried over.
- The response includes PDF source references.

Note: Tokens and signing secrets must never be committed
or shared. This authentication setup is for demonstration only.
