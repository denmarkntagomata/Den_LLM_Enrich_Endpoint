import random
import time

from openai import (
    APIStatusError,
    APITimeoutError,
    AuthenticationError,
    BadRequestError,
    OpenAI,
    PermissionDeniedError,
    RateLimitError,
)

from . import config

_client = None


def get_client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(
            base_url=config.LLM_BASE_URL,
            api_key=config.LLM_API_KEY or "unset",
            timeout=config.LLM_TIMEOUT_SECONDS,
            max_retries=0,  # we implement our own retry policy below, not the SDK's silent default
        )
    return _client


class LLMCallFailed(Exception):
    """Raised when a call could not succeed after our retry policy is exhausted."""


def call_model(system_prompt: str, user_content: str, max_attempts: int = 3) -> tuple[str, dict]:
    """
    Calls the model with an explicit timeout and a retry policy that only
    retries the errors worth retrying: timeouts, 429, and 5xx. Never retries
    400/401/403 — those will still be wrong on the next attempt.

    Returns (raw_text, usage_dict).
    """
    client = get_client()
    attempt = 0
    last_error: Exception | None = None

    while attempt < max_attempts:
        attempt += 1
        try:
            start = time.monotonic()
            resp = client.chat.completions.create(
                model=config.LLM_MODEL,
                temperature=0.2,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_content},
                ],
            )
            duration_ms = round((time.monotonic() - start) * 1000)
            text = resp.choices[0].message.content or ""
            usage = {
                "input_tokens": getattr(resp.usage, "prompt_tokens", None),
                "output_tokens": getattr(resp.usage, "completion_tokens", None),
                "duration_ms": duration_ms,
                "attempt": attempt,
            }
            return text, usage

        except (BadRequestError, AuthenticationError, PermissionDeniedError) as exc:
            # 400 / 401 / 403 — never retried, will still be wrong next time
            raise LLMCallFailed(f"Non-retryable error: {exc}") from exc

        except RateLimitError as exc:
            last_error = exc
            retry_after = _extract_retry_after(exc)
            if attempt < max_attempts:
                _sleep_with_backoff(attempt, retry_after)
                continue
            raise LLMCallFailed(f"Rate limited after {attempt} attempts: {exc}") from exc

        except (APITimeoutError, APIStatusError) as exc:
            # APIStatusError covers 5xx; APITimeoutError covers our explicit timeout firing
            last_error = exc
            if attempt < max_attempts:
                _sleep_with_backoff(attempt, None)
                continue
            raise LLMCallFailed(f"Failed after {attempt} attempts: {exc}") from exc

    raise LLMCallFailed(f"Exhausted retries: {last_error}")


def _extract_retry_after(exc: RateLimitError) -> float | None:
    try:
        header = exc.response.headers.get("retry-after")
        return float(header) if header else None
    except Exception:
        return None


def _sleep_with_backoff(attempt: int, retry_after: float | None) -> None:
    if retry_after is not None:
        time.sleep(retry_after)
        return
    base = 2 ** (attempt - 1)  # 1s, 2s, 4s
    jitter = random.uniform(0, 0.5)
    time.sleep(base + jitter)
