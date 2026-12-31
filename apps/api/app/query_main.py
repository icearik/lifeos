"""Separate query process: no admin configuration, ingestion, or identity routes."""
from fastapi import FastAPI, Request

from .query_routes import router

app = FastAPI(title="LifeOS Query API", version="0.7.3")
app.include_router(router)


@app.middleware("http")
async def private_response(request: Request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/health")
def health():
    # Liveness only; does not give unauthenticated clients DB/model diagnostics.
    return {"status": "ok", "service": "lifeos-query-api"}
