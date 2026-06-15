# NovaMind AI — Free AI via Poe.com

**Poe.com ONLY** — No g4f, no LLM7, no Pollinations. Just pure Poe.com reverse-engineered API.

## Features

- **Text Chat** — GPT-4o, Claude, Gemini, DeepSeek, Qwen, Llama, Grok
- **Image Generation** — DALL-E 3, MidJourney, Stable Diffusion 3, Flux, Leonardo
- **Video Generation** — SORA, RunwayML, Pika, Stable Video Diffusion
- **Streaming** — Full SSE streaming support
- **OpenRouter Compatible** — Same API format and model IDs
- **Live Token Update** — Update Poe token without restarting

## Quick Start

```bash
pip install -r requirements.txt
POE_TOKEN=your_p_b_cookie python server.py
```

## Get Poe Token

1. Login to [poe.com](https://poe.com) (free account)
2. Press **F12** → **Application** → **Cookies** → `https://poe.com`
3. Find cookie named **`p_b`** → copy its value
4. That's your `POE_TOKEN`

## Deploy on Render

### Step 1: Push to GitHub
```bash
cd novamind-ai
git init && git add . && git commit -m "init"
git remote add origin https://github.com/YOU/novamind-ai.git
git push -u origin main
```

### Step 2: Create Render Service
1. Go to [render.com](https://render.com) → Sign up with GitHub
2. **New** → **Web Service** → Connect your repo
3. Settings:
   - Name: `novamind-ai`
   - Runtime: **Docker**
   - Plan: **Free**
4. Environment Variables:
   - `PORT` = `10000`
   - `POE_TOKEN` = *(your p_b cookie from poe.com)*
   - `PROXY_KEY` = `free-router-key`
   - `ADMIN_KEY` = `admin-secret`
5. Click **Create Web Service**
6. Your URL: `https://novamind-ai.onrender.com`

### Step 3: Keep Alive
Use [UptimeRobot](https://uptimerobot.com) to ping `/health` every 5 minutes.

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/` | Landing page |
| GET | `/api/v1/models` | List all models |
| POST | `/api/v1/chat/completions` | Text chat |
| POST | `/api/v1/images/generations` | Image generation |
| POST | `/api/v1/video/generations` | Video generation |
| POST | `/api/v1/update-token` | Update Poe token live |
| GET | `/api/v1/stats` | Usage stats |
| GET | `/health` | Health check |

## Usage Examples

### Text Chat
```python
from openai import OpenAI
client = OpenAI(base_url="https://YOUR-URL/api/v1", api_key="free-router-key")
response = client.chat.completions.create(
    model="openai/gpt-4o",
    messages=[{"role": "user", "content": "Hello!"}]
)
```

### Image Generation
```bash
curl -X POST https://YOUR-URL/api/v1/images/generations \
  -H "Content-Type: application/json" \
  -d '{"prompt":"cute cat in space","model":"openai/dall-e-3"}'
```

### Video Generation
```bash
curl -X POST https://YOUR-URL/api/v1/video/generations \
  -H "Content-Type: application/json" \
  -d '{"prompt":"sunset ocean","model":"openai/sora"}'
```

### Update Token Live
```bash
curl -X POST https://YOUR-URL/api/v1/update-token \
  -H "Content-Type: application/json" \
  -d '{"admin_key":"admin-secret","poe_token":"new_p_b_value"}'
```

## Environment Variables

| Variable | Default | Required | Description |
|----------|---------|----------|-------------|
| `POE_TOKEN` | *(empty)* | **YES** | Poe.com p_b cookie |
| `PORT` | `7860` | No | Server port (Render uses 10000) |
| `PROXY_KEY` | `free-router-key` | No | API key |
| `ADMIN_KEY` | `admin-secret` | No | Admin key for token updates |
| `APP_NAME` | `NovaMind AI` | No | Display name |
| `MAX_TOKENS` | `4096` | No | Default max tokens |
| `POE_PROXY` | *(empty)* | No | HTTP proxy for Poe requests |

## Models (30+)

### Text: GPT-4o, GPT-4.1, O3-Mini, O4-Mini, Claude 3.5 Sonnet, Claude 3 Opus, Gemini 2.5 Pro, Gemini 2.5 Flash, Llama 3.1 405B, Llama 3.3 70B, DeepSeek V3, DeepSeek R1, Qwen3 235B, Mistral Large, Grok 3, Command R+

### Image: DALL-E 3, Stable Diffusion 3, Flux, MidJourney, Leonardo, Playground AI v3

### Video: SORA, RunwayML Gen-3, Pika Labs, Stable Video Diffusion

## License

MIT
