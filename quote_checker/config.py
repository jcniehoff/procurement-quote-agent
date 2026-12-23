"""Settings read from environment variables."""

import os

ALLOWED_MODEL = "claude-haiku-5-5"


def get_model() -> str:
    """Return the model name, or stop if any other model is configured."""
    model = os.environ.get("QUOTE_CHECKER_MODEL", ALLOWED_MODEL)
    if model != ALLOWED_MODEL:
        raise SystemExit(
            f"Error: QUOTE_CHECKER_MODEL is {model!r}, "
            f"but only {ALLOWED_MODEL!r} is allowed."
        )
    return model
