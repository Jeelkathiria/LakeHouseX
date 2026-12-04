# LakeHouseX Development Guide

This guide covers local setup, startup commands, and verification checks for Phase 1.

---

## Prerequisites

- **Node.js** 20+ and **npm** 10+
- **Python** 3.12+
- **Docker** and **Docker Compose**

---

## 1. Environment Configuration

Copy the environment template to create your local `.env` file at the repository root:

```bash
cp .env.example .env
```

On Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

Edit `.env` and replace placeholder credentials (`POSTGRES_PASSWORD`, `DATABASE_URL`, `MINIO_ROOT_USER`, `MINIO_ROOT_PASSWORD`) with local development values. `.env` is excluded from Git via `.gitignore`.

---

## 2. Infrastructure (PostgreSQL & MinIO)

Validate the Compose configuration:

```bash
docker compose config
# Or, if using the standalone binary on Windows:
docker-compose config
```

Start PostgreSQL and MinIO in the background:

```bash
docker compose up -d
```

Check service status and health:

```bash
docker compose ps
```

Stop services (preserving volumes):

```bash
docker compose down
```

Default ports:
- **PostgreSQL**: `localhost:5432`
- **MinIO S3 API**: `http://localhost:9000`
- **MinIO Web Console**: `http://localhost:9001`

---

## 3. Backend (FastAPI)

Create and activate an isolated Python virtual environment inside `backend/`:

### Windows (PowerShell)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### Linux / macOS
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Start the FastAPI development server:

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Verify the health endpoint:

```bash
curl http://localhost:8000/api/health
```

Run backend tests:

```bash
pytest
```

---

## 4. Frontend (React + Vite)

Install dependencies:

```bash
cd frontend
npm install
```

Start the Vite development server:

```bash
npm run dev
```

Frontend runs at `http://localhost:5173`.

Run type-checking and production build:

```bash
npm run build
```

Run ESLint checks:

```bash
npm run lint
```
