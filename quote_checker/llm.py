"""The only place that calls the LLM. Answers are cached in out/."""

import hashlib
import json
from pathlib import Path

from anthropic.types import Message, MessageParam, ToolParam
from pydantic import BaseModel, ValidationError

from quote_checker.config import get_client, get_model

CACHE_DIR = Path("out/llm")


class LLMError(Exception):
    """The LLM gave no usable answer."""


def ask_llm[T: BaseModel](system: str, content: str, answer_type: type[T],
                          model: str | None = None) -> T:
    """Return the answer as `answer_type`, from the cache if possible."""
    model = model or get_model()
    cached = cache_path(system, content, answer_type, model)
    if cached.exists():
        print("Answer from cache, no API call")
        return answer_type.model_validate_json(cached.read_text(encoding="utf-8"))
    answer = call_api(system, content, answer_type, model)
    cached.parent.mkdir(parents=True, exist_ok=True)
    cached.write_text(answer.model_dump_json(indent=2), encoding="utf-8")
    return answer


def cache_path(system: str, content: str, answer_type: type[BaseModel], model: str) -> Path:
    """The name depends on everything that affects the answer, so old answers are never reused."""
    schema = json.dumps(answer_type.model_json_schema(), sort_keys=True)
    key = "\n".join([model, system, schema, content])
    return CACHE_DIR / f"{hashlib.sha256(key.encode()).hexdigest()[:16]}.json"


def call_api[T: BaseModel](system: str, content: str, answer_type: type[T], model: str) -> T:
    try:
        response = get_client().messages.parse(
            model=model,
            max_tokens=8000,
            system=system,
            messages=[{"role": "user", "content": content}],
            output_format=answer_type,
        )
    except ValidationError as error:
        raise LLMError(f"The answer does not fit the schema: {error}") from error
    if response.stop_reason != "end_turn" or response.parsed_output is None:
        raise LLMError(f"No usable answer, stop reason: {response.stop_reason}")
    print_usage(response)
    return response.parsed_output


def ask_with_tools(system: str, messages: list[MessageParam], tools: list[ToolParam]) -> Message:
    """One step of the agent. Not cached here, because the agent caches its whole run."""
    response = get_client().messages.create(
        model=get_model(), max_tokens=8000, system=system, messages=messages, tools=tools,
    )
    print_usage(response)
    return response


def print_usage(response: Message) -> None:
    usage = response.usage
    print(f"API call ({response.model}): {usage.input_tokens} input tokens, "
          f"{usage.output_tokens} output tokens")
