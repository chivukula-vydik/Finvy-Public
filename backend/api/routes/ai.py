import os

import requests as req_lib
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel

from api.config import _MODEL_DIR, AI_ENGINE_URL
from api.db import User
from api.integrations import (
    AGENT_AVAILABLE,
    RAG_AVAILABLE,
    agent_chat,
    get_collection_stats,
    is_qdrant_cloud_reachable,
    rag_chat,
)
from api.market import _run_ingestion, compute_risk_metrics
from api.schemas import ChatMessage, RLHFFeedback
from api.security import get_current_user

router = APIRouter()

# ═══════════════════════════════════════════════════════════════════════════════
#  RLHF ROUTE
# ═══════════════════════════════════════════════════════════════════════════════

# direction the 1-day median should move: too high -> down, too low -> up
_RLHF_DIRECTION = {"TOO_HIGH": -1, "TOO_LOW": 1, "FAIR": 0, "CORRECT": 0}


@router.post("/api/rlhf")
def submit_rlhf(feedback: RLHFFeedback, user: User = Depends(get_current_user)):
    label = feedback.user_feedback.upper()
    if label not in _RLHF_DIRECTION:
        raise HTTPException(400, "user_feedback must be TOO_HIGH, FAIR or TOO_LOW")
    direction = _RLHF_DIRECTION[label]
    # Weight is computed here, never taken from the client (same formula the
    # feedback panel displays).
    ep = max(0.0, min(100.0, float(feedback.error_pct or 0)))
    weight = round(max(0.05, 1.0 - ep / 100.0), 4)
    print(f"[RLHF] {feedback.ticker} | {label} | user={user.id} | w={weight:.4f}")
    try:
        req_lib.post(
            f"{AI_ENGINE_URL}/api/rlhf-internal",
            json={"ticker": feedback.ticker, "prediction": feedback.prediction,
                  "weighted_reward": weight, "direction": direction,
                  "comment": feedback.comment},
            timeout=5,
        )
    except Exception:
        pass
    return {"status": "received", "direction": label, "weighted_reward": weight}


# ═══════════════════════════════════════════════════════════════════════════════
#  RAG ROUTES
# ═══════════════════════════════════════════════════════════════════════════════

@router.post("/api/rag/ingest/{ticker:path}")
def rag_ingest(ticker: str, background_tasks: BackgroundTasks,
               user: User = Depends(get_current_user)):
    if not RAG_AVAILABLE:
        raise HTTPException(503, "RAG modules not installed.")
    background_tasks.add_task(_run_ingestion, ticker, compute_risk_metrics(ticker))
    return {"status": "ingestion_started", "ticker": ticker}


@router.get("/api/rag/status/{ticker:path}")
def rag_status(ticker: str, user: User = Depends(get_current_user)):
    if not RAG_AVAILABLE:
        return {"ready": False, "reason": "rag_not_installed", "chunks": 0, "qdrant_cloud": False}
    if not is_qdrant_cloud_reachable():
        return {"ready": False, "reason": "qdrant_cloud_unreachable", "chunks": 0, "qdrant_cloud": False}
    stats = get_collection_stats(ticker)
    return {
        "ready":        stats["points"] > 0,
        "chunks":       stats["points"],
        "qdrant_cloud": True,
        "reason":       "ok" if stats["points"] > 0 else "no_context_yet",
        "collection":   stats.get("collection", ""),
    }


class AgentChatMessage(BaseModel):
    query:   str
    history: list[dict] = []
    email:   str = ""


@router.post("/api/rag/chat/{ticker:path}")
def rag_chat_endpoint(ticker: str, body: ChatMessage, user: User = Depends(get_current_user)):
    if not RAG_AVAILABLE:
        raise HTTPException(503, "RAG modules not installed.")
    if not body.query.strip():
        raise HTTPException(400, "Query cannot be empty.")
    try:
        return rag_chat(ticker=ticker, query=body.query.strip(), history=body.history)
    except Exception as e:
        raise HTTPException(500, f"Chat engine error: {str(e)}")


@router.post("/api/agent/chat/{ticker:path}")
def agent_chat_endpoint(ticker: str, body: AgentChatMessage, user: User = Depends(get_current_user)):
    if not AGENT_AVAILABLE:
        raise HTTPException(503, "Agent not available.")
    if not body.query.strip():
        raise HTTPException(400, "Query cannot be empty.")
    if not body.email:
        raise HTTPException(400, "Email required for agent chat.")
    if user.email != body.email:
        raise HTTPException(403, "Not allowed to trade for another user")
    try:
        return agent_chat(
            ticker=ticker, email=body.email,
            query=body.query.strip(), history=body.history,
        )
    except Exception as e:
        print(f"[Agent] Chat error: {e}")
        raise HTTPException(500, f"Agent error: {str(e)}")


# ═══════════════════════════════════════════════════════════════════════════════
#  MODEL STATUS
# ═══════════════════════════════════════════════════════════════════════════════

@router.get("/api/model/status")
def model_status():
    ckpt = os.path.join(_MODEL_DIR, "models", "finvy_final.pt")
    return {
        "model_runs_in":      "ai-engine",
        "checkpoint":         ckpt,
        "checkpoint_exists":  os.path.exists(ckpt),
        "agent_available":    AGENT_AVAILABLE,
    }
