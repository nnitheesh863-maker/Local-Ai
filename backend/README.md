# Q-Lattice Studio — Quantized Instruct Chatbot (`backend/` + `frontend/`)

Full-stack chatbot powered by **Qwen2.5-0.5B-Instruct** with runtime quantization and persistent **MongoDB** conversation memory.

## Clean Project Structure

```text
Local_AI/
├── backend/                 # FastAPI + Quantized Qwen2.5-0.5B-Instruct + MongoDB (Render)
│   ├── app/
│   │   ├── main.py          # FastAPI routes (/health, /api/conversations, /api/chat)
│   │   ├── config.py        # Env-driven configuration
│   │   ├── database.py      # MongoDB persistence (+ memory fallback if MONGODB_URI omitted)
│   │   ├── model_service.py # Aligned with model.py, quantize.py, run_model.py
│   │   └── schemas.py       # Pydantic request/response schemas
│   ├── scripts/
│   │   └── seed_db.py       # Idempotent MongoDB Atlas seeder
│   ├── model.py             # Standalone HuggingFace snapshot downloader
│   ├── quantize.py          # Standalone 4-bit BitsAndBytes quantizer & CLI test
│   ├── run_model.py         # Standalone pipeline CLI runner
│   ├── .env.example
│   ├── Procfile
│   ├── render.yaml
│   └── requirements.txt
└── frontend/                # Pure HTML, CSS, JS static app (Vercel)
    ├── index.html
    ├── styles.css
    ├── app.js
    ├── config.js            # Set your Render API URL here
    └── vercel.json
```

## 1. Local Run

### Backend
```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

### Standalone Model Scripts
```powershell
cd backend
$env:HF_DEACTIVATE_ASYNC_LOAD="1"
.\.venv\Scripts\python.exe model.py
.\.venv\Scripts\python.exe quantize.py
.\.venv\Scripts\python.exe run_model.py
```

### Frontend
```powershell
cd frontend
python -m http.server 3000
```
Open `http://localhost:3000`. It automatically points to `http://127.0.0.1:8000` on localhost.

## 2. Deploy Backend on Render

1. Connect the repository in Render and set **Root Directory** to `backend`.
2. **Build Command**: `pip install --no-cache-dir --extra-index-url https://download.pytorch.org/whl/cpu -r requirements.txt`
3. **Start Command**: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
4. **Health Check Path**: `/health`
5. Set Environment Variables:
   - `MONGODB_URI`: your MongoDB Atlas connection string
   - `MONGODB_DB`: `local_ai_chatbot`
   - `CORS_ORIGINS`: your Vercel domain (or `*`)

## 3. Deploy Frontend on Vercel

1. Update `API_BASE_URL` in `frontend/config.js` with your Render service URL (or configure it live in the UI via **Backend Endpoint**).
2. In Vercel, set **Root Directory** to `frontend` and **Framework Preset** to `Other`.
