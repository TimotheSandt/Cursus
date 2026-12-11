"""Point d'entrée de l'API FastAPI."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.chat.routes import router as chat_router
from app.config import get_settings
from app.courses.routes import router as courses_router
from app.db import database_is_up
from app.documents.routes import router as documents_router

app = FastAPI(title="Cursus API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(courses_router)
app.include_router(documents_router)
app.include_router(chat_router)


class Health(BaseModel):
    status: str
    database: bool


@app.get("/api/health", response_model=Health)
def health() -> Health:
    """État de l'API et de la base de données."""
    return Health(status="ok", database=database_is_up())
