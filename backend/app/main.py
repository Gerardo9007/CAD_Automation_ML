import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.database import Base, engine
from app.core.sample_generator import generate_samples
from app.routers import drawings, verification, bom, quotes, feedback, agent

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLE_DIR = os.path.join(BACKEND_DIR, "sample_data")

app = FastAPI(title="CAD Automation ML — PoC API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup():
    Base.metadata.create_all(bind=engine)
    if not os.path.isdir(SAMPLE_DIR) or not os.listdir(SAMPLE_DIR):
        generate_samples(SAMPLE_DIR)


app.include_router(drawings.router)
app.include_router(verification.router)
app.include_router(bom.router)
app.include_router(quotes.router)
app.include_router(feedback.router)
app.include_router(agent.router)


@app.get("/api/health")
def health():
    return {"status": "ok"}
