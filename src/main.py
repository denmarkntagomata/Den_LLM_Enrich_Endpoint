from fastapi import FastAPI

from .routes.enrich import router as enrich_router

app = FastAPI(title="Den LLM Enrich Endpoint")

app.include_router(enrich_router)


@app.get("/health")
async def health():
    return {"status": "ok"}
