"""Settings read from environment variables."""

import os

from anthropic import Anthropic

ALLOWED_MODEL = "claude-haiku-5-5"
REVIEW_MODEL = "claude-sonnet-5-6"  # only for proofreading the mail drafts of the agent


def get_model() -> str:
    """Return the model name, or stop if any other model is configured."""
    model = os.environ.get("QUOTE_CHECKER_MODEL", ALLOWED_MODEL)
    if model != ALLOWED_MODEL:
        raise SystemExit(
            f"Error: QUOTE_CHECKER_MODEL is {model!r}, "
            f"but only {ALLOWED_MODEL!r} is allowed."
        )
    return model


def get_client() -> Anthropic:
    """Return an API client that uses the key of this project."""
    api_key = os.environ.get("QUOTE_CHECKER_API_KEY")
    if not api_key:
        raise SystemExit("Error: QUOTE_CHECKER_API_KEY is not set.")
    return Anthropic(api_key=api_key)
