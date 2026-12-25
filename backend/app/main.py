from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

from app.paths import ENV_FILE
from app.version import VERSION

# Must run before the imports below, which read the variables
load_dotenv(ENV_FILE)

from app.db.database import init_db
from app.api import tasks, calendar, ai, data_transfer, notes, settings
from app.routers import recurring_templates

# Initialize FastAPI app
app = FastAPI(
    title="Horastra API",
    description="AI-assisted calendar planner backend",
    version=VERSION,
)

# CORS configuration for local development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],  # Vite default port
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(tasks.router, prefix="/api/tasks", tags=["tasks"])
app.include_router(calendar.router, prefix="/api/calendar", tags=["calendar"])
app.include_router(ai.router, prefix="/api/ai", tags=["ai"])
app.include_router(settings.router)
app.include_router(notes.router)
app.include_router(data_transfer.router)
app.include_router(recurring_templates.router)


@app.on_event("startup")
async def startup_event():
    """Initialize database on startup"""
    init_db()


@app.get("/api/health")
async def health():
    return {"app": "horastra"}
