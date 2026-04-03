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

## License

Apache-2.0 (aligned with Neuro-SAN ecosystem). FAQ text in `data/faq.json` is sample content for demonstration only.
