"""
FastAPI backend: POST /chat -> Neuro-SAN direct session (multi-turn per conversation_id).

Neuro-SAN integration pattern:
  - DirectAgentSessionFactory + use_direct=True (in-process, no separate agent server).
  - One DirectAgentSession per conversation_id, reused across HTTP requests.
  - Each turn: streaming_chat({"user_message": {"text": ...}}) until a message with done=True.
"""

from __future__ import annotations

import asyncio
import logging
import os
import threading
import uuid
from pathlib import Path
from typing import Any
from typing import Dict
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi import HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field

# Registered in registries/manifest.hocon -> faq_chatbot.hocon
AGENT_NAME = "faq_chatbot"

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

ROOT_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = Path(__file__).resolve().parent / "static"

# Neuro-SAN resolves HOCON includes and imports coded tools from these paths
os.environ["PYTHONPATH"] = str(ROOT_DIR)
os.environ["AGENT_MANIFEST_FILE"] = str(ROOT_DIR / "registries" / "manifest.hocon")
os.environ["AGENT_TOOL_PATH"] = str(ROOT_DIR / "coded_tools")

load_dotenv(ROOT_DIR / ".env", override=True)

def _patch_neuro_san_manifest_env_split() -> None:
    """
    RegistryManifestRestorer splits AGENT_MANIFEST_FILE on spaces for multiple manifests.
    Paths like '.../OneDrive - PwC/...' become invalid segments (PermissionError on '...\\OneDrive').
    If the full env value is a single existing file, keep it as one path.
    """
    from neuro_san.internals.graph.persistence import registry_manifest_restorer as rmr

    def _init(self, manifest_files=None, agent_mapper=None):  # noqa: ANN001
        from neuro_san import REGISTRIES_DIR
        from neuro_san.internals.graph.persistence.agent_filetree_mapper import AgentFileTreeMapper

        self.agent_mapper = agent_mapper
        if not self.agent_mapper:
            self.agent_mapper = AgentFileTreeMapper()

        self.manifest_files = []

        if manifest_files is None:
            manifest_file = os.environ.get("AGENT_MANIFEST_FILE")
            if manifest_file is None:
                manifest_file = REGISTRIES_DIR.get_file_in_basis("manifest.hocon")
            if manifest_file:
                if os.path.isfile(manifest_file):
                    use_files = [manifest_file]
                else:
                    use_files = manifest_file.split(" ")
                self.manifest_files.extend(use_files)
        elif isinstance(manifest_files, str):
            if os.path.isfile(manifest_files):
                self.manifest_files.append(manifest_files)
            else:
                self.manifest_files.extend(manifest_files.split(" "))
        else:
            self.manifest_files = manifest_files

        self.logger = logging.getLogger(self.__class__.__name__)

    rmr.RegistryManifestRestorer.__init__ = _init


_patch_neuro_san_manifest_env_split()

_NEURO_LOCK = threading.Lock()
_sessions: Dict[str, Any] = {}
_factory: Optional[Any] = None


def _get_factory():
    global _factory
    if _factory is None:
        from neuro_san.client.agent_session_factory import DirectAgentSessionFactory

        _factory = DirectAgentSessionFactory()
    return _factory


def _chat_turn(conversation_id: str, user_text: str) -> str:
    """
    Run one Neuro-SAN user turn: reuse the DirectAgentSession for this conversation_id,
    send a user_message payload, drain streaming_chat until done.

    The global lock serializes Neuro-SAN calls for this demo (avoids deadlocks when
    multiple HTTP clients hit the server concurrently).
    """
    # Shape expected by Neuro-SAN direct sessions (text-only user turn).
    payload: Dict[str, Any] = {
        "user_message": {
            "text": user_text,
        }
    }
    messages: list = []
    with _NEURO_LOCK:
        if conversation_id not in _sessions:
            factory = _get_factory()
            _sessions[conversation_id] = factory.create_session(
                agent_name=AGENT_NAME,
                use_direct=True,
                metadata={"conversation_id": conversation_id},
            )
        session = _sessions[conversation_id]
        stream = session.streaming_chat(payload)
        for chat_msg in stream:
            messages.append(chat_msg)
            if chat_msg.get("done") is True:
                break

    if not messages:
        raise RuntimeError("Agent returned no messages")

    last = messages[-1]
    response = last.get("response")
    if isinstance(response, dict) and "text" in response:
        return str(response["text"])

    raise RuntimeError(f"Unexpected agent response shape: {last!r}")


class ChatRequest(BaseModel):
    """Client chat turn. Omit conversation_id to start a new Neuro-SAN session (server assigns UUID)."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {"message": "How do I download my premium receipt?"},
                {
                    "message": "What about last year?",
                    "conversation_id": "550e8400-e29b-41d4-a716-446655440000",
                },
            ]
        }
    )

    message: str = Field(..., min_length=1, max_length=8000, description="User message for this turn.")
    conversation_id: Optional[str] = Field(
        default=None,
        description="Omit to start a new conversation; reuse the value from the previous response for multi-turn.",
    )


class ChatResponse(BaseModel):
    """Always JSON: use error field for agent failures; HTTP 4xx only for client/validation errors."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "reply": "You can download receipts from the portal under Billing…",
                    "conversation_id": "550e8400-e29b-41d4-a716-446655440000",
                    "error": None,
                }
            ]
        }
    )

    reply: str = Field("", description="Assistant text; empty when error is set.")
    conversation_id: str = Field(..., description="Pass back on the next request for the same chat thread.")
    error: Optional[str] = Field(None, description="Set when the agent run failed; reply may be empty.")


class HealthResponse(BaseModel):
    status: str
    manifest_exists: bool
    tool_path_exists: bool
    faq_exists: bool


app = FastAPI(
    title="FAQ Chatbot API",
    version="1.0.0",
    description=(
        "REST API for the FAQ assistant: **POST /chat** drives a Neuro-SAN direct multi-agent session; "
        "**GET /health** checks local registry and data files. OpenAPI /docs for interactive try-out."
    ),
    openapi_tags=[
        {"name": "chat", "description": "Neuro-SAN-backed conversation turns."},
        {"name": "meta", "description": "Service health and static UI."},
    ],
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", response_model=HealthResponse, tags=["meta"])
def health() -> HealthResponse:
    manifest = Path(os.environ["AGENT_MANIFEST_FILE"])
    tools = Path(os.environ["AGENT_TOOL_PATH"])
    faq = ROOT_DIR / "data" / "faq.json"
    return HealthResponse(
        status="ok",
        manifest_exists=manifest.is_file(),
        tool_path_exists=tools.is_dir(),
        faq_exists=faq.is_file(),
    )


@app.post("/chat", response_model=ChatResponse, tags=["chat"])
async def chat(body: ChatRequest) -> ChatResponse:
    cid = body.conversation_id or str(uuid.uuid4())
    text = body.message.strip()
    if not text:
        raise HTTPException(status_code=400, detail="message is empty")

    try:
        reply = await asyncio.to_thread(_chat_turn, cid, text)
        return ChatResponse(reply=reply, conversation_id=cid, error=None)
    except HTTPException:
        raise
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.exception("chat failed: %s", exc)
        return ChatResponse(
            reply="",
            conversation_id=cid,
            error=str(exc),
        )


if STATIC_DIR.is_dir():
    app.mount(
        "/assets",
        StaticFiles(directory=str(STATIC_DIR / "assets")),
        name="assets",
    )


@app.get("/", tags=["meta"])
async def index() -> FileResponse:
    index_path = STATIC_DIR / "index.html"
    if not index_path.is_file():
        raise HTTPException(status_code=404, detail="UI not built; missing static/index.html")
    return FileResponse(index_path)
