"""
═══════════════════════════════════════════════════════════════
  NovaMind AI — Poe.com Free AI Service
  Text + Image + Video • Deploy on Render
═══════════════════════════════════════════════════════════════

Source: Poe.com ONLY (reverse-engineered GraphQL API)
Requires: POE_TOKEN (p_b session cookie from poe.com)

Endpoints:
  GET  /                              Landing page
  GET  /api/v1/models                 List all models
  POST /api/v1/chat/completions       Text chat (OpenRouter-compatible)
  POST /api/v1/images/generations     Image generation
  POST /api/v1/video/generations      Video generation
  POST /api/v1/update-token           Update Poe token live
  GET  /api/v1/stats                  Usage stats
  GET  /health                        Health check
  GET  /v1/models                     Alias
  POST /v1/chat/completions           Alias
"""

import os
import re
import json
import time
import uuid
import random
import asyncio
import logging
from pathlib import Path
from datetime import datetime
from typing import Optional

import httpx
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse, StreamingResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

# ═══════════════════════════════════════════════════════════
#  CONFIG
# ═══════════════════════════════════════════════════════════

POE_TOKEN    = os.getenv("POE_TOKEN", "")
PROXY_KEY    = os.getenv("PROXY_KEY", "free-router-key")
ADMIN_KEY    = os.getenv("ADMIN_KEY", "admin-secret")
APP_NAME     = os.getenv("APP_NAME", "NovaMind AI")
PORT         = int(os.getenv("PORT", "7860"))
MAX_TOKENS   = int(os.getenv("MAX_TOKENS", "4096"))

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("novamind")

# ═══════════════════════════════════════════════════════════
#  FASTAPI APP
# ═══════════════════════════════════════════════════════════

app = FastAPI(
    title=APP_NAME,
    description="Poe.com Free AI Service — Text + Image + Video",
    version="3.0.0",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

STATIC_DIR = Path(__file__).parent / "static"
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# ═══════════════════════════════════════════════════════════
#  STATS
# ═══════════════════════════════════════════════════════════

stats = {
    "total_requests": 0,
    "success_requests": 0,
    "failed_requests": 0,
    "models_used": {},
    "start_time": time.time(),
    "last_request": None,
}


# ═══════════════════════════════════════════════════════════
#  POE.COM CLIENT
#  Reverse-engineered from ibrahimv0app-maker repos
#  Uses p_b session cookie for authentication
# ═══════════════════════════════════════════════════════════

POE_USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:127.0) Gecko/20100101 Firefox/127.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Safari/605.1.15",
]

# Proxies for rate limit bypass (optional — set POE_PROXY env var)
POE_PROXY = os.getenv("POE_PROXY", "")


class PoeClient:
    """
    Poe.com reverse-engineered API client.
    
    Authentication: p_b session cookie from poe.com
    Endpoints:
      - https://poe.com/api/gql_POST       (GraphQL queries)
      - https://poe.com/api/receive_POST    (Send/receive messages)
    """

    def __init__(self, token: str):
        self.token = token
        self.base_url = "https://poe.com"
        self.headers = {
            "Cookie": f"p_b={token}",
            "Content-Type": "application/json",
            "User-Agent": random.choice(POE_USER_AGENTS),
            "Referer": "https://poe.com/",
            "Origin": "https://poe.com",
            "Accept": "application/json",
            "Accept-Language": "en-US,en;q=0.9",
            "Sec-Fetch-Dest": "empty",
            "Sec-Fetch-Mode": "cors",
            "Sec-Fetch-Site": "same-origin",
        }
        self._bots_cache = None
        self._bots_cache_time = 0

    def _get_ua(self) -> str:
        return random.choice(POE_USER_AGENTS)

    def _get_proxies(self) -> Optional[dict]:
        if POE_PROXY:
            return {"http://": POE_PROXY, "https://": POE_PROXY}
        return None

    async def list_bots(self) -> list:
        """Fetch all available bots from Poe.com"""
        if self._bots_cache and (time.time() - self._bots_cache_time) < 300:
            return self._bots_cache

        headers = {**self.headers, "User-Agent": self._get_ua()}
        payload = {
            "query": """query {
                viewer {
                    availableBots {
                        botId
                        displayName
                        description
                    }
                }
            }"""
        }

        try:
            async with httpx.AsyncClient(timeout=30, proxies=self._get_proxies()) as client:
                resp = await client.post(
                    f"{self.base_url}/api/gql_POST",
                    headers=headers,
                    json=payload,
                )

            if resp.status_code == 401:
                log.error("[poe] Token expired or invalid — 401")
                return []
            if resp.status_code == 429:
                log.warning("[poe] Rate limited on list_bots")
                return self._bots_cache or []
            if resp.status_code >= 400:
                log.warning(f"[poe] list_bots error: {resp.status_code}")
                return self._bots_cache or []

            data = resp.json()
            bots = data.get("data", {}).get("viewer", {}).get("availableBots", [])
            self._bots_cache = bots
            self._bots_cache_time = time.time()
            log.info(f"[poe] Found {len(bots)} bots")
            return bots

        except Exception as e:
            log.error(f"[poe] list_bots failed: {e}")
            return self._bots_cache or []

    async def send_message(
        self,
        bot_name: str,
        message: str,
        stream: bool = False,
        chat_id: Optional[str] = None,
        context_id: Optional[str] = None,
    ):
        """
        Send a message to a Poe bot.
        
        Args:
            bot_name: The bot ID (e.g., "GPT-4o", "DALL-E 3", "SORA")
            message: The user's message/prompt
            stream: Whether to stream the response
            chat_id: Optional chat ID for multi-turn conversations
            context_id: Optional context ID for conversation continuity
        
        Returns:
            If stream=False: dict with 'text', 'attachments', 'chat_id', 'context_id'
            If stream=True: StreamingResponse with SSE chunks
        """
        headers = {**self.headers, "User-Agent": self._get_ua()}

        # Build GraphQL mutation
        payload = {
            "query": """mutation SendMessage($input: SendMessageInput!) {
                sendMessage(input: $input) {
                    id
                    text
                    attachments { url type }
                    chatId
                    contextId
                }
            }""",
            "variables": {
                "input": {
                    "botId": bot_name,
                    "message": message,
                    "chatId": chat_id,
                    "contextId": context_id,
                }
            },
        }

        try:
            async with httpx.AsyncClient(timeout=180, proxies=self._get_proxies()) as client:
                if stream:
                    async with client.stream(
                        "POST",
                        f"{self.base_url}/api/receive_POST",
                        headers=headers,
                        json=payload,
                    ) as resp:
                        if resp.status_code == 401:
                            raise Exception("Poe token expired — update POE_TOKEN")
                        if resp.status_code == 429:
                            raise Exception("Poe rate limited — slow down")
                        if resp.status_code >= 400:
                            body = await resp.aread()
                            raise Exception(f"Poe error {resp.status_code}: {body[:200]}")
                        return self._stream_response(resp)

                else:
                    resp = await client.post(
                        f"{self.base_url}/api/receive_POST",
                        headers=headers,
                        json=payload,
                    )

            if resp.status_code == 401:
                raise Exception("Poe token expired — update POE_TOKEN")
            if resp.status_code == 429:
                raise Exception("Poe rate limited — slow down or rotate token")
            if resp.status_code >= 400:
                raise Exception(f"Poe error: {resp.status_code}")

            data = resp.json()
            msg = data.get("data", {}).get("sendMessage", {})
            return {
                "text": msg.get("text", ""),
                "attachments": msg.get("attachments", []),
                "chat_id": msg.get("chatId"),
                "context_id": msg.get("contextId"),
            }

        except httpx.TimeoutException:
            raise Exception("Poe request timed out (180s limit)")
        except Exception as e:
            if "Poe" in str(e) or "token" in str(e).lower() or "rate" in str(e).lower():
                raise
            raise Exception(f"Poe request failed: {e}")

    def _stream_response(self, response):
        """Parse Poe streaming response into OpenAI SSE format"""
        async def generate():
            full_text = ""
            async for line in response.aiter_lines():
                if not line or not line.strip():
                    continue

                try:
                    # Poe sends newline-delimited JSON chunks
                    data = json.loads(line)

                    # Extract incremental text
                    text = data.get("text", "")
                    if text and text != full_text:
                        new_text = text[len(full_text):]
                        full_text = text

                        chunk = {
                            "id": f"chatcmpl-{uuid.uuid4().hex[:12]}",
                            "object": "chat.completion.chunk",
                            "created": int(time.time()),
                            "model": "novamind-ai",
                            "choices": [{
                                "index": 0,
                                "delta": {"content": new_text},
                                "finish_reason": None,
                            }],
                        }
                        yield f"data: {json.dumps(chunk)}\n\n"

                    # Check for completion
                    status = data.get("status", "")
                    if status == "complete":
                        break

                    # Check for attachments (images/videos in response)
                    attachments = data.get("attachments", [])
                    if attachments:
                        for att in attachments:
                            att_type = att.get("type", "image")
                            att_url = att.get("url", "")
                            if att_url:
                                chunk = {
                                    "id": f"chatcmpl-{uuid.uuid4().hex[:12]}",
                                    "object": "chat.completion.chunk",
                                    "created": int(time.time()),
                                    "model": "novamind-ai",
                                    "choices": [{
                                        "index": 0,
                                        "delta": {"content": f"\n![{att_type}]({att_url})\n"},
                                        "finish_reason": None,
                                    }],
                                }
                                yield f"data: {json.dumps(chunk)}\n\n"

                except json.JSONDecodeError:
                    # Forward SSE lines as-is
                    if line.startswith("data: "):
                        yield f"{line}\n\n"
                    continue

            # Final stop chunk
            final = {
                "id": f"chatcmpl-{uuid.uuid4().hex[:12]}",
                "object": "chat.completion.chunk",
                "created": int(time.time()),
                "model": "novamind-ai",
                "choices": [{
                    "index": 0,
                    "delta": {},
                    "finish_reason": "stop",
                }],
            }
            yield f"data: {json.dumps(final)}\n\n"
            yield "data: [DONE]\n\n"

        return StreamingResponse(generate(), media_type="text/event-stream")

    async def generate_image(self, prompt: str, bot_name: str = "DALL-E-3"):
        """Generate an image via a Poe bot"""
        result = await self.send_message(bot_name, prompt, stream=False)
        attachments = result.get("attachments", [])
        text = result.get("text", "")

        images = [a for a in attachments if a.get("type") == "image"]
        if not images and attachments:
            images = attachments

        return {
            "text": text,
            "images": [a.get("url", "") for a in images if a.get("url")],
        }

    async def generate_video(self, prompt: str, bot_name: str = "SORA"):
        """Generate a video via a Poe bot"""
        result = await self.send_message(bot_name, prompt, stream=False)
        attachments = result.get("attachments", [])
        text = result.get("text", "")

        videos = [a for a in attachments if a.get("type") == "video"]
        if not videos and attachments:
            videos = attachments

        return {
            "text": text,
            "videos": [a.get("url", "") for a in videos if a.get("url")],
        }

    async def check_token(self) -> bool:
        """Check if the current token is valid"""
        try:
            async with httpx.AsyncClient(timeout=15, proxies=self._get_proxies()) as client:
                resp = await client.get(
                    self.base_url,
                    headers={**self.headers, "User-Agent": self._get_ua()},
                    follow_redirects=True,
                )
            return resp.status_code == 200
        except:
            return False


# ─── Global Poe client ───
poe_client: Optional[PoeClient] = None

if POE_TOKEN:
    poe_client = PoeClient(POE_TOKEN)
    log.info(f"[poe] Client initialized with token ({POE_TOKEN[:8]}...)")
else:
    log.warning("[poe] No POE_TOKEN set! Set POE_TOKEN env var to enable the service.")


# ═══════════════════════════════════════════════════════════
#  MODEL REGISTRY — All models go through Poe.com
# ═══════════════════════════════════════════════════════════

MODEL_REGISTRY = {
    # ─── TEXT MODELS ────────────────────────────────
    "openai/gpt-4o": {
        "name": "GPT-4o",
        "context_length": 128000,
        "modality": "text",
        "pricing": {"prompt": "0", "completion": "0"},
        "bot_name": "GPT-4o",
    },
    "openai/gpt-4.1": {
        "name": "GPT-4.1",
        "context_length": 1047576,
        "modality": "text",
        "pricing": {"prompt": "0", "completion": "0"},
        "bot_name": "GPT-4.1",
    },
    "openai/gpt-4.1-mini": {
        "name": "GPT-4.1 Mini",
        "context_length": 1047576,
        "modality": "text",
        "pricing": {"prompt": "0", "completion": "0"},
        "bot_name": "GPT-4.1-Mini",
    },
    "openai/gpt-4.1-nano": {
        "name": "GPT-4.1 Nano",
        "context_length": 1047576,
        "modality": "text",
        "pricing": {"prompt": "0", "completion": "0"},
        "bot_name": "GPT-4.1-Nano",
    },
    "openai/o3-mini": {
        "name": "O3 Mini",
        "context_length": 200000,
        "modality": "text",
        "pricing": {"prompt": "0", "completion": "0"},
        "bot_name": "O3-Mini",
    },
    "openai/o4-mini": {
        "name": "O4 Mini",
        "context_length": 200000,
        "modality": "text",
        "pricing": {"prompt": "0", "completion": "0"},
        "bot_name": "O4-Mini",
    },
    "anthropic/claude-3.5-sonnet": {
        "name": "Claude 3.5 Sonnet",
        "context_length": 200000,
        "modality": "text",
        "pricing": {"prompt": "0", "completion": "0"},
        "bot_name": "Claude-3.5-Sonnet",
    },
    "anthropic/claude-3-opus": {
        "name": "Claude 3 Opus",
        "context_length": 200000,
        "modality": "text",
        "pricing": {"prompt": "0", "completion": "0"},
        "bot_name": "Claude-3-Opus",
    },
    "anthropic/claude-3-haiku": {
        "name": "Claude 3 Haiku",
        "context_length": 200000,
        "modality": "text",
        "pricing": {"prompt": "0", "completion": "0"},
        "bot_name": "Claude-3-Haiku",
    },
    "google/gemini-2.5-pro": {
        "name": "Gemini 2.5 Pro",
        "context_length": 1048576,
        "modality": "text",
        "pricing": {"prompt": "0", "completion": "0"},
        "bot_name": "Gemini-2.5-Pro",
    },
    "google/gemini-2.5-flash": {
        "name": "Gemini 2.5 Flash",
        "context_length": 1048576,
        "modality": "text",
        "pricing": {"prompt": "0", "completion": "0"},
        "bot_name": "Gemini-2.5-Flash",
    },
    "meta-llama/llama-3.1-405b-instruct": {
        "name": "Llama 3.1 405B",
        "context_length": 131072,
        "modality": "text",
        "pricing": {"prompt": "0", "completion": "0"},
        "bot_name": "Llama-3.1-405B",
    },
    "meta-llama/llama-3.3-70b-instruct": {
        "name": "Llama 3.3 70B",
        "context_length": 131072,
        "modality": "text",
        "pricing": {"prompt": "0", "completion": "0"},
        "bot_name": "Llama-3.3-70B",
    },
    "deepseek/deepseek-chat": {
        "name": "DeepSeek V3",
        "context_length": 131072,
        "modality": "text",
        "pricing": {"prompt": "0", "completion": "0"},
        "bot_name": "DeepSeek-V3",
    },
    "deepseek/deepseek-r1": {
        "name": "DeepSeek R1",
        "context_length": 163840,
        "modality": "text",
        "pricing": {"prompt": "0", "completion": "0"},
        "bot_name": "DeepSeek-R1",
    },
    "qwen/qwen3-235b-a22b": {
        "name": "Qwen3 235B",
        "context_length": 131072,
        "modality": "text",
        "pricing": {"prompt": "0", "completion": "0"},
        "bot_name": "Qwen3-235B",
    },
    "mistralai/mistral-large": {
        "name": "Mistral Large",
        "context_length": 131072,
        "modality": "text",
        "pricing": {"prompt": "0", "completion": "0"},
        "bot_name": "Mistral-Large",
    },
    "x-ai/grok-3": {
        "name": "Grok 3",
        "context_length": 131072,
        "modality": "text",
        "pricing": {"prompt": "0", "completion": "0"},
        "bot_name": "Grok-3",
    },
    "cohere/command-r-plus": {
        "name": "Command R+",
        "context_length": 128000,
        "modality": "text",
        "pricing": {"prompt": "0", "completion": "0"},
        "bot_name": "Command-R-Plus",
    },

    # ─── IMAGE MODELS ───────────────────────────────
    "openai/dall-e-3": {
        "name": "DALL-E 3",
        "context_length": 4096,
        "modality": "image",
        "pricing": {"prompt": "0", "completion": "0"},
        "bot_name": "DALL-E-3",
    },
    "stability/stable-diffusion-3": {
        "name": "Stable Diffusion 3",
        "context_length": 4096,
        "modality": "image",
        "pricing": {"prompt": "0", "completion": "0"},
        "bot_name": "StableDiffusion3",
    },
    "black-forest-labs/flux": {
        "name": "Flux",
        "context_length": 4096,
        "modality": "image",
        "pricing": {"prompt": "0", "completion": "0"},
        "bot_name": "Flux",
    },
    "midjourney/midjourney": {
        "name": "MidJourney",
        "context_length": 4096,
        "modality": "image",
        "pricing": {"prompt": "0", "completion": "0"},
        "bot_name": "Midjourney",
    },
    "leonardo/leonardo": {
        "name": "Leonardo AI",
        "context_length": 4096,
        "modality": "image",
        "pricing": {"prompt": "0", "completion": "0"},
        "bot_name": "Leonardo",
    },
    "playground/playground-v3": {
        "name": "Playground AI v3",
        "context_length": 4096,
        "modality": "image",
        "pricing": {"prompt": "0", "completion": "0"},
        "bot_name": "Playground-v3",
    },

    # ─── VIDEO MODELS ───────────────────────────────
    "openai/sora": {
        "name": "SORA",
        "context_length": 4096,
        "modality": "video",
        "pricing": {"prompt": "0", "completion": "0"},
        "bot_name": "SORA",
    },
    "runwayml/runway-gen-3": {
        "name": "RunwayML Gen-3",
        "context_length": 4096,
        "modality": "video",
        "pricing": {"prompt": "0", "completion": "0"},
        "bot_name": "Runway-Gen3",
    },
    "pika/pika-labs": {
        "name": "Pika Labs",
        "context_length": 4096,
        "modality": "video",
        "pricing": {"prompt": "0", "completion": "0"},
        "bot_name": "Pika",
    },
    "stability/stable-video-diffusion": {
        "name": "Stable Video Diffusion",
        "context_length": 4096,
        "modality": "video",
        "pricing": {"prompt": "0", "completion": "0"},
        "bot_name": "StableVideoDiffusion",
    },
}


# ═══════════════════════════════════════════════════════════
#  HELPER — Convert messages to Poe prompt
# ═══════════════════════════════════════════════════════════

def _messages_to_prompt(messages: list) -> str:
    """Convert OpenAI-style messages to a single prompt for Poe"""
    parts = []
    for msg in messages:
        role = msg.get("role", "user")
        content = msg.get("content", "")
        if role == "system":
            parts.append(f"[System Instructions]: {content}")
        elif role == "user":
            parts.append(f"[User]: {content}")
        elif role == "assistant":
            parts.append(f"[Assistant]: {content}")
    return "\n\n".join(parts)


# ═══════════════════════════════════════════════════════════
#  API ENDPOINTS
# ═══════════════════════════════════════════════════════════

@app.get("/")
async def root():
    """Root — landing page"""
    index_path = STATIC_DIR / "index.html"
    if index_path.exists():
        return FileResponse(str(index_path))
    return {
        "status": "ok",
        "name": APP_NAME,
        "version": "3.0.0",
        "poe_connected": poe_client is not None,
        "models_available": len(MODEL_REGISTRY),
    }


@app.get("/api/v1/models")
async def list_models():
    """OpenRouter-compatible model listing"""
    models_data = []
    for model_id, info in MODEL_REGISTRY.items():
        modality = info.get("modality", "text")
        models_data.append({
            "id": model_id,
            "name": info["name"],
            "object": "model",
            "created": 1700000000,
            "owned_by": "novamind",
            "context_length": info["context_length"],
            "architecture": {
                "modality": f"text->{modality}",
                "input_modalities": ["text"],
                "output_modalities": [modality],
                "tokenizer": "NovaMind",
            },
            "pricing": {
                "prompt": info["pricing"]["prompt"],
                "completion": info["pricing"]["completion"],
            },
            "top_provider": {
                "context_length": info["context_length"],
                "max_completion_tokens": 4096,
                "is_moderated": False,
            },
            "per_request_limits": None,
            "supported_parameters": [
                "temperature", "top_p", "max_tokens",
                "stream", "stop", "frequency_penalty", "presence_penalty",
            ],
        })

    return {"object": "list", "data": models_data}


@app.post("/api/v1/chat/completions")
async def chat_completions(request: Request):
    """OpenRouter-compatible chat completions"""
    stats["total_requests"] += 1
    stats["last_request"] = datetime.utcnow().isoformat()

    if not poe_client:
        raise HTTPException(503, detail={
            "message": "Poe token not configured. Set POE_TOKEN environment variable.",
            "code": 503,
            "type": "config_error",
        })

    try:
        body = await request.json()
    except:
        raise HTTPException(400, detail={"message": "Invalid JSON body", "code": 400})

    model_id = body.get("model", "")
    messages = body.get("messages", [])
    stream = body.get("stream", False)

    if not model_id:
        raise HTTPException(400, detail={
            "message": "Model is required",
            "code": 400,
            "type": "invalid_request_error",
        })

    if not messages:
        raise HTTPException(400, detail={
            "message": "Messages are required",
            "code": 400,
            "type": "invalid_request_error",
        })

    if model_id not in MODEL_REGISTRY:
        stats["failed_requests"] += 1
        available = list(MODEL_REGISTRY.keys())[:15]
        raise HTTPException(404, detail={
            "message": f"Model '{model_id}' not found. Available: {available}...",
            "code": 404,
            "type": "model_not_found_error",
        })

    entry = MODEL_REGISTRY[model_id]
    bot_name = entry["bot_name"]

    # Track usage
    if model_id not in stats["models_used"]:
        stats["models_used"][model_id] = 0
    stats["models_used"][model_id] += 1

    try:
        prompt = _messages_to_prompt(messages)
        result = await poe_client.send_message(bot_name, prompt, stream=stream)

        # Streaming — already a StreamingResponse
        if isinstance(result, StreamingResponse):
            stats["success_requests"] += 1
            return result

        # Non-streaming — format as OpenRouter response
        content = result.get("text", "")
        attachments = result.get("attachments", [])

        # Add attachment URLs to content
        for att in attachments:
            url = att.get("url", "")
            att_type = att.get("type", "image")
            if url:
                content += f"\n![{att_type}]({url})\n"

        stats["success_requests"] += 1
        return {
            "id": f"chatcmpl-{uuid.uuid4().hex[:12]}",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": "novamind-ai",
            "choices": [{
                "index": 0,
                "message": {"role": "assistant", "content": content},
                "finish_reason": "stop",
            }],
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        }

    except HTTPException:
        raise
    except Exception as e:
        stats["failed_requests"] += 1
        log.error(f"[chat] Request failed for {model_id}: {e}")
        raise HTTPException(502, detail={
            "message": f"Poe request failed for '{model_id}': {str(e)}",
            "code": 502,
            "type": "upstream_error",
        })


@app.post("/api/v1/images/generations")
async def images_generations(request: Request):
    """OpenAI-compatible image generation"""
    stats["total_requests"] += 1
    stats["last_request"] = datetime.utcnow().isoformat()

    if not poe_client:
        raise HTTPException(503, detail={
            "message": "Poe token not configured. Set POE_TOKEN to enable image generation.",
        })

    try:
        body = await request.json()
    except:
        raise HTTPException(400, detail={"message": "Invalid JSON body"})

    prompt = body.get("prompt", "")
    model = body.get("model", "openai/dall-e-3")
    n = body.get("n", 1)
    size = body.get("size", "1024x1024")

    if not prompt:
        raise HTTPException(400, detail={"message": "Prompt is required"})

    # Find the bot name
    if model in MODEL_REGISTRY:
        bot_name = MODEL_REGISTRY[model]["bot_name"]
    else:
        # Default to DALL-E 3
        bot_name = "DALL-E-3"

    try:
        result = await poe_client.generate_image(prompt, bot_name)
        stats["success_requests"] += 1

        images = result.get("images", [])
        if not images:
            # Sometimes Poe returns the image URL in the text
            text = result.get("text", "")
            url_match = re.findall(r'https?://[^\s\)]+\.(?:png|jpg|jpeg|webp)', text)
            images = url_match if url_match else []

        # Pad if needed
        while len(images) < n:
            images.append(images[0] if images else "")

        return {
            "created": int(time.time()),
            "data": [{"url": u, "revised_prompt": prompt} for u in images[:n]],
        }

    except HTTPException:
        raise
    except Exception as e:
        stats["failed_requests"] += 1
        raise HTTPException(502, detail={"message": f"Image generation failed: {str(e)}"})


@app.post("/api/v1/video/generations")
async def video_generations(request: Request):
    """Video generation endpoint"""
    stats["total_requests"] += 1
    stats["last_request"] = datetime.utcnow().isoformat()

    if not poe_client:
        raise HTTPException(503, detail={
            "message": "Poe token not configured. Set POE_TOKEN to enable video generation.",
        })

    try:
        body = await request.json()
    except:
        raise HTTPException(400, detail={"message": "Invalid JSON body"})

    prompt = body.get("prompt", "")
    model = body.get("model", "openai/sora")

    if not prompt:
        raise HTTPException(400, detail={"message": "Prompt is required"})

    if model in MODEL_REGISTRY:
        bot_name = MODEL_REGISTRY[model]["bot_name"]
    else:
        bot_name = "SORA"

    try:
        result = await poe_client.generate_video(prompt, bot_name)
        stats["success_requests"] += 1

        videos = result.get("videos", [])
        if not videos:
            text = result.get("text", "")
            url_match = re.findall(r'https?://[^\s\)]+\.(?:mp4|webm|mov)', text)
            videos = url_match if url_match else []

        return {
            "created": int(time.time()),
            "data": [{"url": v, "revised_prompt": prompt} for v in videos],
        }

    except HTTPException:
        raise
    except Exception as e:
        stats["failed_requests"] += 1
        raise HTTPException(502, detail={"message": f"Video generation failed: {str(e)}"})


# ─── OpenRouter-compatible aliases ────────────────

@app.get("/v1/models")
async def list_models_v1():
    return await list_models()


@app.post("/v1/chat/completions")
async def chat_completions_v1(request: Request):
    return await chat_completions(request)


# ─── STATS ──────────────────────────────────────────

@app.get("/api/v1/stats")
async def get_stats():
    return {
        "uptime_seconds": int(time.time() - stats["start_time"]),
        "total_requests": stats["total_requests"],
        "success_requests": stats["success_requests"],
        "failed_requests": stats["failed_requests"],
        "success_rate": f"{(stats['success_requests'] / max(stats['total_requests'], 1) * 100):.1f}%",
        "models_used": stats["models_used"],
        "last_request": stats["last_request"],
        "available_models": len(MODEL_REGISTRY),
        "poe_connected": poe_client is not None,
    }


# ─── HEALTH ─────────────────────────────────────────

@app.get("/health")
async def health():
    return {
        "status": "ok" if poe_client else "no_token",
        "uptime": int(time.time() - stats["start_time"]),
        "models": len(MODEL_REGISTRY),
        "poe": "connected" if poe_client else "no_token",
    }


# ─── UPDATE TOKEN ───────────────────────────────────

@app.post("/api/v1/update-token")
async def update_token(request: Request):
    """Update Poe token without restarting the server"""
    try:
        body = await request.json()
    except:
        raise HTTPException(400, detail={"message": "Invalid JSON"})

    key = body.get("admin_key", "")
    new_token = body.get("poe_token", "")

    if key != ADMIN_KEY:
        raise HTTPException(403, detail={"message": "Invalid admin key"})

    if not new_token:
        raise HTTPException(400, detail={"message": "poe_token is required"})

    global poe_client, POE_TOKEN
    POE_TOKEN = new_token
    poe_client = PoeClient(new_token)

    log.info(f"[poe] Token updated! Models: {len(MODEL_REGISTRY)}")

    return {
        "status": "ok",
        "message": "Poe token updated successfully",
        "models_available": len(MODEL_REGISTRY),
    }


# ─── STARTUP ────────────────────────────────────────

@app.on_event("startup")
async def startup():
    log.info("=" * 55)
    log.info(f"  {APP_NAME} v3.0.0 Starting...")
    log.info(f"  Source: Poe.com ONLY")
    log.info(f"  Models: {len(MODEL_REGISTRY)}")
    log.info(f"  Poe:    {'Connected' if poe_client else 'NO TOKEN — service disabled'}")
    log.info(f"  Port:   {PORT}")
    log.info("=" * 55)

    if not poe_client:
        log.warning("")
        log.warning("  ⚠️  NO POE_TOKEN SET!")
        log.warning("  Set the POE_TOKEN environment variable:")
        log.warning("  1. Login to poe.com")
        log.warning("  2. DevTools → Application → Cookies → p_b")
        log.warning("  3. Copy the p_b cookie value")
        log.warning("  4. Set POE_TOKEN=that_value")
        log.warning("")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=PORT)
