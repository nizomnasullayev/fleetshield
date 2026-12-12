import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import cdl_ocr
from .config import settings
from .database import engine
from .migrate import upgrade_database
from .routers import auth, company, dashboard, documents, drivers, fmcsa, imports, reminders, team, trucks
from .reminders import start_scheduler, stop_scheduler

log = logging.getLogger("fleetshield")
# Show our own INFO logs (e.g. CDL scan results) next to uvicorn's in the terminal.
logging.basicConfig(level=logging.WARNING, format="%(levelname)s:     %(name)s - %(message)s")
log.setLevel(logging.INFO)


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.jwt_secret == "change-me":
        log.warning("JWT_SECRET is the default value. Set a real secret in backend/.env before going live.")
    # Create or update the tables with Alembic migrations (backend/migrations).
    if settings.auto_migrate:
        upgrade_database(engine)
    # Load the OCR models in the background so startup stays fast and the first CDL scan isn't slow.
    threading.Thread(target=cdl_ocr.warm_up, daemon=True).start()
    # Daily email/Telegram reminders and the Telegram bot (background threads).
    if settings.reminders_scheduler:
        start_scheduler()
    yield
    stop_scheduler()


app = FastAPI(title="FleetShield API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(drivers.router)
app.include_router(trucks.router)
app.include_router(documents.router)
app.include_router(dashboard.router)
app.include_router(company.router)
app.include_router(fmcsa.router)
app.include_router(reminders.router)
app.include_router(team.router)
app.include_router(imports.router)


@app.get("/api/health")
def health():
    return {"status": "ok"}
