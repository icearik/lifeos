from fastapi import FastAPI, HTTPException

from app.database import check_database
from app.identity import router as identity_router
from app.workspaces import router as workspace_router


app = FastAPI(
    title="LifeOS API",
    description="Personal Intelligence Platform",
    version="0.1.0",
)


app.include_router(identity_router)
app.include_router(workspace_router)

@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "lifeos-api",
    }


@app.get("/health/db")
def database_health():
    if not check_database():
        raise HTTPException(
            status_code=503,
            detail="Database unavailable",
        )

    return { 
        "status": "ok",
        "database": "connected",
    }
