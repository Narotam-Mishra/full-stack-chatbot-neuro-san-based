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

- **`GET /health`** — manifest / FAQ file presence checks.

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

## License

Apache-2.0 (aligned with Neuro-SAN ecosystem). FAQ text in `data/faq.json` is sample content for demonstration only.
