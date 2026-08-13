from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from ..llm import config
from ..llm.client import LLMCallFailed
from ..llm.parse import EnrichmentQuarantined, enrich
from ..llm.schema import Category, EnrichRequest, EnrichResponse, QualityFlag

router = APIRouter()


STUB_RESPONSE = EnrichResponse(
    category=Category.FICTION,
    summary="Stub response — LLM_STUB=1, no model was called.",
    quality_flags=[],
    confidence=0.99,
)

FALLBACK_RESPONSE = EnrichResponse(
    category=Category.OTHER,
    summary="LLM enrichment is currently disabled; manual review required.",
    quality_flags=[QualityFlag.AMBIGUOUS_CATEGORY],
    confidence=0.0,
)


@router.post("/enrich")
async def enrich_record(request: Request):
    # Manual validation (not FastAPI's automatic body model) so we control
    # the exact 400 response shape the assignment requires.
    try:
        body = await request.json()
    except Exception:
        return JSONResponse(status_code=400, content={"error": "body", "message": "Request body must be valid JSON"})

    try:
        enrich_request = EnrichRequest.model_validate(body)
    except ValidationError as exc:
        first_error = exc.errors()[0]
        field = ".".join(str(p) for p in first_error["loc"])
        return JSONResponse(
            status_code=400,
            content={"error": field, "message": first_error["msg"]},
        )

    # Kill switch — checked before spending anything
    if not config.LLM_ENABLED:
        return FALLBACK_RESPONSE.model_dump(mode="json")

    # Stub mode — for development, zero model calls
    if config.LLM_STUB:
        return STUB_RESPONSE.model_dump(mode="json")

    try:
        result = enrich(enrich_request)
        return result.model_dump(mode="json")
    except EnrichmentQuarantined as exc:
        return JSONResponse(
            status_code=422,
            content={"error": "validation_failed", "message": f"Model output could not be validated: {exc.reason}"},
        )
    except LLMCallFailed as exc:
        return JSONResponse(
            status_code=504,
            content={"error": "upstream_timeout", "message": str(exc)},
        )
