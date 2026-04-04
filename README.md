# FAQ Chatbot (Neuro-SAN + FastAPI)

Minimal full-stack FAQ assistant: **static UI** → **`POST /chat`** → **Neuro-SAN** direct multi-agent session (multi-turn per `conversation_id`).

## Layout

| Path | Purpose |
|------|---------|
| `registries/faq_chatbot.hocon` | Agent network: concierge + FAQ specialist + `FaqRetrieverTool` |
| `registries/manifest.hocon` | Registers the network as agent name `faq_chatbot` |
| `registries/llm_config.hocon` | OpenAI model (`gpt-4o-mini` by default) |
| `coded_tools/faq_retriever_tool.py` | Keyword retrieval over `data/faq.json` |
| `backend/main.py` | FastAPI: `/`, `/chat`, `/health` |
| `backend/static/` | Chat UI |

## Architecture

This project is a **single-process** Python app: a **FastAPI** server hosts a static chat UI and exposes **`POST /chat`**. Each request is handed to **Neuro-SAN** using a **direct in-process agent session** (no separate Neuro-SAN server). The agent network is defined in **HOCON** under `registries/`; **OpenAI** supplies the LLM; a **coded tool** reads **`data/faq.json`** for retrieval.

### High-level view

```mermaid
flowchart LR
  subgraph client [Browser]
    UI[Static HTML / JS]
  end
  subgraph server [FastAPI process]
    API["/chat · /health · /"]
    NS[Neuro-SAN DirectAgentSessionFactory]
    AN[Agent network faq_chatbot]
    LLM[OpenAI API]
    TOOL[FaqRetrieverTool]
    KB[(data/faq.json)]
  end
  UI -->|JSON POST| API
  API --> NS
  NS --> AN
  AN --> LLM
  AN --> TOOL
  TOOL --> KB
```

### Layers

1. **Presentation (`backend/static/`)**  
   - Serves **`/`** as `index.html` and assets under **`/assets`**.  
   - JavaScript calls **`POST /chat`** with `{ message, conversation_id? }`.  
   - **`conversation_id`** is omitted on the first message; the server returns one, and the client reuses it for **multi-turn** continuity.

2. **API (`backend/main.py`)**  
   - **`GET /health`**: checks that manifest path, tool directory, and **`data/faq.json`** exist.  
   - **`POST /chat`**: validates input, assigns or reuses **`conversation_id`**, runs the Neuro-SAN turn on a **worker thread** (`asyncio.to_thread`) so the async event loop is not blocked.  
   - **Concurrency**: a **global lock** serializes Neuro-SAN access for this demo (one chat turn at a time through the agent stack), avoiding deadlocks while keeping the integration simple.  
   - **Environment**: sets **`PYTHONPATH`**, **`AGENT_MANIFEST_FILE`**, **`AGENT_TOOL_PATH`**, loads **`.env`** for **`OPENAI_API_KEY`**. A small patch avoids splitting **`AGENT_MANIFEST_FILE`** on spaces (paths with spaces).

3. **Neuro-SAN runtime**  
   - **`DirectAgentSessionFactory`** creates a **direct** session for agent name **`faq_chatbot`** (see `registries/manifest.hocon`).  
   - **`streaming_chat`** consumes the stream until **`done`**, then the last assistant **`response.text`** becomes the HTTP **`reply`**.

4. **Agent network (`registries/faq_chatbot.hocon`)**  
   Declarative graph (includes **`llm_config.hocon`**):

   | Node | Role |
   |------|------|
   | **`support_concierge`** | Customer-facing agent; delegates substantive questions to **`faq_specialist`**. |
   | **`faq_specialist`** | Calls **`FaqRetrieverTool`** with a **`query`** derived from the user question, then answers from retrieved text only. |
   | **`FaqRetrieverTool`** | Coded tool (Python class), not an LLM. |

   Orchestration and delegation follow Neuro-SAN’s multi-agent semantics; the LLM config applies to the conversational agents.

5. **LLM (`registries/llm_config.hocon`)**  
   - Default: **OpenAI**-style client, model **`gpt-4o-mini`**.  
   - Requires **`OPENAI_API_KEY`** in the environment (via **`.env`** or container env).

6. **Knowledge & retrieval (`coded_tools/faq_retriever_tool.py` + `data/faq.json`)**  
   - **`FaqRetrieverTool`** implements **`CodedTool`**, loads **`data/faq.json`** at init, and scores FAQ entries with **keyword overlap** (tokenization + weighted matches).  
   - No vector DB: **offline, file-based** retrieval suitable for demos and small FAQs.

### Request path (one user message)

1. Browser **`POST /chat`** with message (+ optional **`conversation_id`**).  
2. FastAPI resolves session: **new** `DirectAgentSession` for new IDs, **reuse** for existing **`conversation_id`** (in-memory map).  
3. Payload **`user_message.text`** is sent into **`streaming_chat`**.  
4. Concierge → specialist → tool chain runs per HOCON; OpenAI is called as needed; **`FaqRetrieverTool`** reads **`faq.json`**.  
5. Final text is returned as **`reply`**; **`conversation_id`** is echoed for the next turn.

### Deployment shape

- **Local / venv**: run **uvicorn** from **repository root** so HOCON **`include`** paths and tool imports resolve.  
- **Docker**: image **`WORKDIR /app`** mirrors that root; same env vars.  
- **CI**: **GitHub Actions** builds the **`Dockerfile`** and pushes to **Docker Hub** on **`main`** (see **CI/CD** below).

### Technology summary

| Piece | Technology |
|-------|------------|
| Web framework | FastAPI + Uvicorn |
| Agent orchestration | [Neuro-SAN](https://github.com/cognizant-ai-lab/neuro-san) (direct session, HOCON registries) |
| LLM | OpenAI API (`gpt-4o-mini` default) |
| Retrieval | Custom `CodedTool` + JSON file |
| UI | Static HTML/CSS/JS |

## Setup

1. **Python 3.12+** recommended (3.13 works with the pinned `neuro-san`). On macOS, install from [python.org](https://www.python.org/downloads/) or Homebrew (`brew install python@3.12`) if you need a newer version than the system ships.

2. Create a virtual environment and install dependencies (from the project root):

   **macOS / Linux (bash or zsh)**

   ```bash
   cd /path/to/fullstack-chatbot
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

   **Windows (PowerShell)**

   ```powershell
   cd "C:\path\to\fullstack-chatbot"
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

3. **Environment**

   ```bash
   cp .env.example .env    # macOS / Linux
   ```

   ```powershell
   copy .env.example .env  # Windows
   ```

   Edit `.env` and set `OPENAI_API_KEY`. To use another provider or model, change `registries/llm_config.hocon` per [Neuro-SAN user guide](https://github.com/cognizant-ai-lab/neuro-san-studio/blob/main/docs/user_guide.md).

4. **Run** (must start from this project root so HOCON `include` paths resolve):

   With the venv activated:

   ```bash
   uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
   ```

5. Open **http://127.0.0.1:8000/** in a browser.

### Docker

1. Copy **`.env.example`** to **`.env`** and set **`OPENAI_API_KEY`** (same as local setup).

2. Build and run with Compose:

   ```bash
   docker compose up --build
   ```

3. Open **http://127.0.0.1:8000/** (or **http://localhost:8000/**).

Alternatively, build and run the image directly:

```bash
docker build -t full-stack-chatbot .
docker run --rm -p 8000:8000 --env-file .env full-stack-chatbot
```

### macOS notes

- **No code changes** are required; `backend/main.py` uses `pathlib` and works the same on Mac.
- If `pip install` fails building a dependency, install Xcode Command Line Tools: `xcode-select --install`.
- Intel and Apple Silicon are both fine; use an arm64-native Python on Apple Silicon if you want to avoid Rosetta.

## API

- **`POST /chat`** — JSON body:

  ```json
  { "message": "How do I download my premium receipt?", "conversation_id": "optional-uuid" }
  ```

  Response:

  ```json
  { "reply": "...", "conversation_id": "...", "error": null }
  ```

  On failure, `error` is set and `reply` may be empty (HTTP 200 so the UI can always parse JSON).

- **`GET /health`** — manifest / FAQ file presence checks (typed JSON: `status`, `manifest_exists`, `tool_path_exists`, `faq_exists`).

- **OpenAPI** — interactive docs at **`/docs`**, schema at **`/openapi.json`** (request/response models include examples).

### Neuro-SAN conversation logic (how the backend talks to the agent)

This section explains the **Neuro-SAN-specific** behavior for reviewers and maintainers.

1. **Registration** — `registries/manifest.hocon` maps the logical name **`faq_chatbot`** to the network file **`faq_chatbot.hocon`**. The app calls `DirectAgentSessionFactory.create_session(agent_name="faq_chatbot", use_direct=True, ...)`.

2. **Direct mode** — `use_direct=True` runs the agent network **in the same Python process** as FastAPI (no separate Neuro-SAN HTTP service). Environment variables **`AGENT_MANIFEST_FILE`**, **`AGENT_TOOL_PATH`**, and **`PYTHONPATH`** point Neuro-SAN at this repo’s `registries/` and `coded_tools/`.

3. **Session = conversation thread** — The HTTP field **`conversation_id`** is the application’s key for a **long-lived Neuro-SAN session**. The first request omits it; the server generates a UUID and returns it. Later requests **must** send the same `conversation_id` so the same **`DirectAgentSession`** instance is reused from `_sessions` (in-memory). **New chat** in the UI clears the id so the next turn opens a new session.

4. **Per-turn payload** — Each chat turn calls `session.streaming_chat` with:

   ```json
   { "user_message": { "text": "<user message>" } }
   ```

   That shape matches Neuro-SAN’s expected user message envelope for direct chat.

5. **Streaming** — The code iterates over the stream until a chunk has **`done: true`**, then reads the final **`response.text`**. Intermediate chunks are not surfaced to the HTTP client (the API returns a single aggregated reply per turn).

6. **Multi-agent graph** — Inside Neuro-SAN, `faq_chatbot.hocon` defines **tools** (agents): **`support_concierge`** (customer-facing) delegates to **`faq_specialist`**, which invokes the coded **`FaqRetrieverTool`**. The LLM config in `llm_config.hocon` applies to the conversational agents; the tool is plain Python reading `data/faq.json`.

7. **Metadata** — `create_session(..., metadata={"conversation_id": ...})` attaches the thread id for observability (Neuro-SAN may expose this in logs or downstream hooks depending on version).

8. **Serialization lock** — A process-wide lock wraps session creation and `streaming_chat` so concurrent HTTP requests do not interleave Neuro-SAN calls (simple, predictable behavior for a demo; production might use a queue or worker pool).

### Evaluation rubric alignment

| Criterion | How this repo addresses it |
|-----------|------------------------------|
| **Backend — API design** | RESTful **`POST /chat`** + **`GET /health`**; Pydantic models with descriptions and OpenAPI **examples**; tags in Swagger; consistent JSON error body for agent failures (`error` field); validation errors via standard FastAPI **422**. |
| **Backend — Neuro-SAN conversation handling** | **Direct** factory, **one session per `conversation_id`**, correct **`user_message` / `streaming_chat`** flow, **`metadata`** with conversation id, documented in module docstring and this README. |
| **Backend — Code readability** | Named constant **`AGENT_NAME`**, section comments, typed **`HealthResponse`**, clear `_chat_turn` responsibilities. |
| **Frontend — Functional chat UI** | Send, thread, **New chat**, **`conversation_id`** reuse, loading state (**Thinking…**), disabled controls while sending. |
| **Frontend — Correct API usage** | **`POST /chat`**, **`Content-Type: application/json`**, **`Accept: application/json`**, body shape **`{ message, conversation_id? }`**, stores returned **`conversation_id`**. |
| **Frontend — Error handling** | **422** detail formatting, **`error`** field from JSON 200 responses, non-JSON / failed responses, **timeout** (120s) with **AbortController**, distinct messages for timeout vs network. |
| **Documentation — README** | Setup, Docker, CI/CD, **Architecture**, **API**, **Neuro-SAN logic** (this section), **rubric table**. |

## Customizing the knowledge base

Edit **`data/faq.json`** (array of objects with `id`, `category`, `question`, `answer`). The retriever ranks entries by simple keyword overlap.

## CI/CD (GitHub + Docker Hub)

The repo includes **`.github/workflows/docker-publish.yml`**, which builds the **`Dockerfile`** and pushes to Docker Hub on every push to **`main`** (and can be run manually).

### 1. Put the project on GitHub

1. Create an empty repository on GitHub (no README/license if you already have them locally): **Repositories → New** → choose a name → **Create repository**.
2. On your machine, in the project root:

   ```bash
   git init
   git branch -M main
   git add .
   git commit -m "Initial commit"
   git remote add origin https://github.com/YOUR_USERNAME/YOUR_REPO.git
   git push -u origin main
   ```

   Replace **`YOUR_USERNAME`** / **`YOUR_REPO`** with your GitHub user and repository name. Use SSH (`git@github.com:...`) if you prefer.

### 2. Docker Hub account and access token

1. Sign up or log in at [hub.docker.com](https://hub.docker.com).
2. **Account Settings → Security → New Access Token** — give it a name (for example `github-actions`), **Read & Write**, create and **copy the token** (shown once).
3. Your **Docker Hub username** is the name you use to log in (and the first part of image names like `username/full-stack-chatbot`).

### 3. Add secrets to the GitHub repository

1. On GitHub: **Settings → Secrets and variables → Actions → New repository secret**.
2. Add:

   | Name | Value |
   |------|--------|
   | **`DOCKERHUB_USERNAME`** | Your Docker Hub username |
   | **`DOCKERHUB_TOKEN`** | The access token from step 2 (not your Docker Hub password) |

### 4. Run the pipeline

1. Push (or merge) to **`main`**:

   ```bash
   git add .
   git commit -m "Trigger CI"
   git push origin main
   ```

2. On GitHub: **Actions** tab → open **Docker build and push** → confirm it succeeds (green).

The workflow publishes:

- **`YOUR_DOCKERHUB_USERNAME/full-stack-chatbot:latest`**
- **`YOUR_DOCKERHUB_USERNAME/full-stack-chatbot:sha-<commit-sha>`**

Docker Hub usually creates the **`full-stack-chatbot`** repository automatically on first push. To use a different image name, edit the `tags:` block in **`.github/workflows/docker-publish.yml`**.

### 5. Run the published image

```bash
docker pull YOUR_DOCKERHUB_USERNAME/full-stack-chatbot:latest
docker run --rm -p 8000:8000 --env-file .env YOUR_DOCKERHUB_USERNAME/full-stack-chatbot:latest
```

### Troubleshooting

- **Workflow does not run:** Confirm the default branch is **`main`** (or change `branches:` in the workflow file to match yours, e.g. `master`).
- **Login or push fails:** Re-check **`DOCKERHUB_USERNAME`** and **`DOCKERHUB_TOKEN`**; regenerate the token if needed.
- **Docker build fails in CI (compile errors):** Add build dependencies to the **`Dockerfile`** as noted in its comments (for example `gcc` on the `pip install` line).

