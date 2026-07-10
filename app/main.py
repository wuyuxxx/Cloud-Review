from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from app.api.routes import router

app = FastAPI(title="Project Report Scorer", version="0.1.0")

# API routes take priority
app.include_router(router)

# Serve static web UI — single page app, everything else falls through to index
app.mount("/", StaticFiles(directory="app/web", html=True), name="web")
