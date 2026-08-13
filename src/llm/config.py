import os

LLM_BASE_URL = os.environ.get("LLM_BASE_URL", "https://openrouter.ai/api/v1")
LLM_API_KEY = os.environ.get("LLM_API_KEY", "")
LLM_MODEL = os.environ.get("LLM_MODEL", "openrouter/free")

# Kill switch: set to "false" to disable the model entirely and return a
# deterministic fallback. Default is enabled.
LLM_ENABLED = os.environ.get("LLM_ENABLED", "true").lower() != "false"

# Stub mode: set to "1" to skip the model entirely and return a fixed,
# schema-valid response. Used for developing/testing without spending quota.
LLM_STUB = os.environ.get("LLM_STUB", "0") == "1"

# An explicit timeout. The official SDK default is 10 minutes, which is not
# a real timeout for an HTTP endpoint.
LLM_TIMEOUT_SECONDS = float(os.environ.get("LLM_TIMEOUT_SECONDS", "30"))

PROMPT_VERSION = "enrich-v1"
PROMPT_PATH = os.path.join(os.path.dirname(__file__), "..", "prompts", f"{PROMPT_VERSION}.md")

LOG_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "logs")
QUARANTINE_LOG_PATH = os.path.join(LOG_DIR, "quarantine.jsonl")
COST_LOG_PATH = os.path.join(LOG_DIR, "costs.jsonl")
