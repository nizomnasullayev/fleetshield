# FleetShield

Simple safety & DOT compliance for trucking carriers: drivers, trucks, documents and expiry alerts in one place.

- **frontend/**: React + Vite + TypeScript, plain CSS. Its only runtime dependencies are `react` and `react-dom`.
- **backend/**: Python + FastAPI + SQLAlchemy + PostgreSQL

## What V1 does

| Area | Features |
|---|---|
| Accounts | Sign up creates a company and its owner. Sign in uses a JWT token. Each company only sees its own data. |
| Drivers | CDL number/state/expiry, medical card expiry, hire date, active/inactive status. **Drop a CDL to fill the form** (see below) |
| Trucks | Unit, VIN, make/model/year, plate, registration, annual inspection, insurance |
| Documents | **Drag & drop** one or many PDF/JPG/PNG files (max 10 MB each) anywhere on the page. Type is detected from the file name. Attach to a driver or truck, optional expiry date |
| Dashboard | Counts, plus a "Needs attention" list (expired and due within 30 days) |
| Activity | Every create/update/delete/upload is logged with who and when |

### CDL scanning

In the Add/Edit driver window, drop a photo or PDF of a CDL. The name, CDL number, state and expiry date are filled in for you to check before saving. The file can also be saved to the driver's documents.

- **Back of the license (recommended):** the PDF417 barcode is decoded on your server (`zxing-cpp`). It's free and exact, and nothing is sent anywhere.
- **Front of the license (optional):** if `ANTHROPIC_API_KEY` is set in `backend/.env`, photos without a barcode are read by Claude. **This sends the image to Anthropic.** Leave the key empty to keep everything local.

## Run it locally (Windows)

### 1. Database (once)

Create an empty database named `fleetshield` in PostgreSQL. You can use pgAdmin, or run this in a terminal:

```powershell
& "C:\Program Files\PostgreSQL\18\bin\createdb.exe" -U postgres fleetshield
```

### 2. Backend

```powershell
cd backend
python -m venv .venv                    # once
.\.venv\Scripts\pip install -r requirements.txt   # once
copy .env.example .env                  # once, then edit DATABASE_URL and JWT_SECRET
.\.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
```

Tables are created automatically on first start. API docs: http://localhost:8000/docs

### 3. Frontend

```powershell
cd frontend
npm install       # once
npm run dev
```

Open http://localhost:5173. Requests to `/api` are forwarded to the backend on port 8000.

## Project layout

```
backend/app/
  main.py          app setup, CORS, routers
  config.py        settings from .env
  database.py      SQLAlchemy engine/session
  models.py        tables: companies, users, drivers, trucks, documents, audit_logs
  schemas.py       request/response shapes (Pydantic)
  security.py      password hashing, JWT, current user
  audit.py         activity log helper
  routers/         auth, drivers, trucks, documents, dashboard (+ activity)

frontend/src/
  main.tsx, App.tsx   entry + routes
  router.tsx          tiny router (no library)
  api.ts, auth.tsx    API calls and login state
  styles.css          all styles
  components/         layout, modal, icons, expiry badge
  pages/              Landing, AuthPages, Dashboard, Drivers, Trucks, Documents, Activity
```

## Next steps (planned)

1. Alembic migrations (replace auto-create of tables)
2. FMCSA lookup by DOT number (carrier info, inspections, violations)
3. Email/SMS reminders for expiring items (background job)
4. Team members and roles
5. AI assistant over fleet data
