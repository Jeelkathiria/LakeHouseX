# LakeHouseX
<<<<<<< HEAD

LakeHouseX is an end-to-end **Data Lakehouse Platform** engineered to demonstrate production-oriented Data Engineering architecture, modular service design, and modern web observability.

## Current Implementation Status

**Phase 1: Project Foundation & Setup (In Progress / Foundation Complete)**

| Component | Status | Notes |
| --- | --- | --- |
| Repository & directory structure | Implemented | Modular `frontend/`, `backend/`, `infrastructure/`, `data/`, `docs/`, `scripts/` layout |
| Environment & security baseline | Implemented | `.env.example`, `.gitignore`, environment-driven CORS, database, and MinIO configuration |
| Frontend foundation | Implemented | React + TypeScript + Vite + Tailwind CSS + React Router + shadcn/ui & Recharts prepared |
| Backend API foundation | Implemented | FastAPI + Uvicorn + Pydantic Settings + SQLAlchemy base + `GET /api/health` + pytest |
| Core infrastructure (Compose) | Implemented | PostgreSQL 16 and MinIO with persistent volumes, health checks, and port mappings |
| Landing page & dashboard UI | Planned | Scheduled for Phase 2+ |
| Data ingestion, Spark, Airflow, Iceberg, dbt | Planned | Scheduled for later phases |

## Technology Stack

### Frontend
- **React** + **TypeScript** + **Vite**
- **Tailwind CSS** (`@tailwindcss/vite`)
- **shadcn/ui** (prepared via `components.json`, CSS theme tokens, and `cn` utility)
- **React Router** (`react-router-dom`)
- **Recharts** (prepared for upcoming analytical visualizations)

### Backend
- **Python 3.12+**
- **FastAPI** + **Uvicorn**
- **Pydantic** & **pydantic-settings**
- **SQLAlchemy** + **psycopg** (prepared database integration)
- **pytest** + **httpx**

### Infrastructure (Phase 1)
- **Docker** & **Docker Compose**
- **PostgreSQL 16** (metadata and application persistence)
- **MinIO** (S3-compatible object storage for lakehouse zones)

### Planned Integrations (Future Phases)
- **Apache Spark / PySpark** — distributed ETL/ELT processing
- **Apache Airflow** — workflow orchestration and scheduling
- **Apache Iceberg** — open table format with ACID transactions and time travel
- **dbt** — SQL-based transformations and data quality testing

## Quick Start

1. **Create local environment file:**
   ```bash
   cp .env.example .env
   ```
   Update the placeholder passwords in `.env` before starting services.

2. **Start infrastructure services (PostgreSQL & MinIO):**
   ```bash
   docker compose up -d
   ```

3. **Start the backend API:**
   ```bash
   cd backend
   python -m venv .venv
   # Activate virtual environment (Windows PowerShell: .\.venv\Scripts\Activate.ps1 | Linux/macOS: source .venv/bin/activate)
   pip install -r requirements.txt
   uvicorn app.main:app --reload
   ```
   Health endpoint: `http://localhost:8000/api/health`

4. **Start the frontend dev server:**
   ```bash
   cd frontend
   npm install
   npm run dev
   ```
   Frontend dev server: `http://localhost:5173`

## Documentation

- [Architecture Overview](docs/architecture.md)
- [Development Guide](docs/development.md)
=======
LakeHouseX – An end-to-end data lakehouse platform for scalable data ingestion, distributed processing, workflow orchestration, and analytics using PySpark, Apache Airflow, and Apache Iceberg.
>>>>>>> origin/main
