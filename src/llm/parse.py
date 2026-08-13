import json
import re
import time
from pathlib import Path

from pydantic import ValidationError

from . import config
from .client import call_model
from .schema import EnrichRequest, EnrichResponse


class EnrichmentQuarantined(Exception):
    """Raised when the model's output could not be made valid, even after one repair attempt."""

    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(reason)


def _strip_code_fence(text: str) -> str:
    """Models like to wrap JSON in ```json ... ``` — strip that if present."""
    text = text.strip()
    match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
    if match:
        return match.group(1)
    # Fallback: find the first { and last } if no fence present
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start : end + 1]
    return text


def _load_prompt() -> str:
    return Path(config.PROMPT_PATH).read_text(encoding="utf-8")


def _log_cost(usage: dict, repaired: bool) -> None:
    Path(config.LOG_DIR).mkdir(parents=True, exist_ok=True)
    line = {
        "prompt_version": config.PROMPT_VERSION,
        "model": config.LLM_MODEL,
        **usage,
        "repaired": repaired,
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    with open(config.COST_LOG_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(line) + "\n")
    print(json.dumps({"event": "llm_call", **line}))  # structured stdout log, twelve-factor style


def _log_quarantine(request: EnrichRequest, raw_output: str, error: str) -> None:
    Path(config.LOG_DIR).mkdir(parents=True, exist_ok=True)
    line = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "prompt_version": config.PROMPT_VERSION,
        "input": request.model_dump(mode="json"),
        "raw_output": raw_output,
        "error": error,
    }
    with open(config.QUARANTINE_LOG_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(line) + "\n")


def enrich(request: EnrichRequest) -> EnrichResponse:
    """
    The full trustworthy loop: build prompt -> call model -> parse -> validate
    -> repair once on failure -> quarantine + raise if still invalid.
    Never returns raw model text to the caller.
    """
    system_prompt = _load_prompt()
    user_content = json.dumps(request.model_dump(mode="json"))

    raw_text, usage = call_model(system_prompt, user_content)
    parsed, error = _try_parse_and_validate(raw_text)

    if parsed is not None:
        _log_cost(usage, repaired=False)
        return parsed

    # Repair retry: hand the model its own broken output plus the error
    repair_user_content = (
        f"{user_content}\n\n"
        f"Your previous answer was rejected for this reason: {error}\n"
        f"Your previous answer was: {raw_text}\n"
        f"Return only corrected JSON matching the schema."
    )
    raw_text_2, usage_2 = call_model(system_prompt, repair_user_content)
    parsed_2, error_2 = _try_parse_and_validate(raw_text_2)

    if parsed_2 is not None:
        _log_cost(usage_2, repaired=True)
        return parsed_2

    _log_cost(usage_2, repaired=True)
    _log_quarantine(request, raw_text_2, error_2 or "unknown validation error")
    raise EnrichmentQuarantined(error_2 or "unknown validation error")


def _try_parse_and_validate(raw_text: str) -> tuple[EnrichResponse | None, str | None]:
    cleaned = _strip_code_fence(raw_text)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        return None, f"invalid JSON: {exc}"

    try:
        return EnrichResponse.model_validate(data), None
    except ValidationError as exc:
        return None, str(exc)
