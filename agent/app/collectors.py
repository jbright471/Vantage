from collections import deque
from collections.abc import Sequence
from datetime import UTC, datetime
import hashlib
import json
import os
import subprocess
from typing import Any
from uuid import uuid4

import httpx

DEFAULT_AGENT_OLLAMA_BASE_URLS = ("http://127.0.0.1:11434",)
AGENT_OLLAMA_BASE_URLS_ENV = "VANTAGE_AGENT_OLLAMA_BASE_URLS"
AGENT_NODE_ID_ENV = "VANTAGE_AGENT_NODE_ID"
DEFAULT_AGENT_NODE_ID = "remote-agent"
CAPABILITY_CHECK_PROMPT = (
    "Complete this deterministic inference handshake. Return exactly one JSON object and no Markdown: "
    '{"mode":"inference","json":true,"notes":"ok"}'
)
CAPABILITY_CHECK_EXPECTED = {"mode": "inference", "json": True, "notes": "ok"}
RECENT_RUNS: deque[dict] = deque(maxlen=25)
DEFAULT_EVAL_NUM_PREDICT = 512
DEFAULT_MAX_LLM_RESPONSE_CHARS = 65536


def _bounded_env_int(name: str, default: int, *, minimum: int, maximum: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError:
        return default
    return max(minimum, min(value, maximum))


def _bounded_response_text(value: Any) -> str:
    response_text = str(value)
    maximum = _bounded_env_int(
        "VANTAGE_LLM_MAX_RESPONSE_CHARS",
        DEFAULT_MAX_LLM_RESPONSE_CHARS,
        minimum=1024,
        maximum=1_000_000,
    )
    if len(response_text) > maximum:
        raise RuntimeError("LLM response exceeded the configured size limit")
    return response_text


def resolve_agent_node_id() -> str:
    return os.getenv(AGENT_NODE_ID_ENV, DEFAULT_AGENT_NODE_ID).strip() or DEFAULT_AGENT_NODE_ID


def resolve_ollama_base_urls() -> list[str]:
    raw_urls = os.getenv(AGENT_OLLAMA_BASE_URLS_ENV)
    if raw_urls:
        candidates = [part.strip() for part in raw_urls.split(",")]
    else:
        candidates = list(DEFAULT_AGENT_OLLAMA_BASE_URLS)

    return [candidate.rstrip("/") for candidate in candidates if candidate.strip()]


def _parse_ollama_tags_payload(payload: dict) -> list[dict]:
    rows: list[dict] = []
    for model in payload.get("models", []):
        model_name = model.get("name")
        if not model_name:
            continue
        rows.append(
            {
                "model_name": model_name,
                "model_digest": model.get("digest"),
                "available": True,
            }
        )
    return rows


def _merge_models(model_groups: Sequence[list[dict]]) -> list[dict]:
    merged: dict[tuple[str, str | None], dict] = {}
    for group in model_groups:
        for model in group:
            key = (model["model_name"], model.get("model_digest"))
            merged[key] = model
    return sorted(merged.values(), key=lambda model: model["model_name"])


def _run_id(*parts: str) -> str:
    stable = "::".join(parts)
    return hashlib.sha256(stable.encode("utf-8")).hexdigest()


def _active_model_runs() -> list[dict]:
    runs: list[dict] = []
    observed_at = datetime.now(UTC)
    node_id = resolve_agent_node_id()
    for base_url in resolve_ollama_base_urls():
        try:
            response = httpx.get(f"{base_url}/api/ps", timeout=5.0)
            response.raise_for_status()
        except Exception:
            continue

        for model in response.json().get("models", []):
            model_name = model.get("name") or model.get("model")
            if not model_name:
                continue

            digest = model.get("digest") or ""
            run_id = _run_id("ollama_loaded_model", node_id, model_name, digest, base_url)
            runs.append(
                {
                    "run_id": run_id,
                    "source_type": "remote_agent",
                    "detail_type": "ollama_loaded_model",
                    "source_id": f"ollama-ps:{base_url}:{model_name}",
                    "node_id": node_id,
                    "model_name": model_name,
                    "action_type": "infer",
                    "status": "running",
                    "started_at": observed_at,
                    "ended_at": None,
                    "duration_ms": None,
                    "summary": f"Model {model_name} is currently loaded on {node_id}",
                    "metadata_json": {
                        "base_url": base_url,
                        "digest": model.get("digest"),
                        "size_vram": model.get("size_vram"),
                        "expires_at": model.get("expires_at"),
                    },
                }
            )
    return runs


def _record_run(run: dict) -> dict:
    RECENT_RUNS.appendleft(run)
    return run


def _score_expected_json(response_text: str, expected_json: dict[str, Any]) -> dict[str, Any]:
    if not expected_json:
        return {"passed": True, "score": None, "reason": "no_expected_json"}
    try:
        parsed = json.loads(response_text)
    except json.JSONDecodeError:
        return {"passed": False, "score": 0.0, "reason": "response_not_json"}
    if not isinstance(parsed, dict):
        return {"passed": False, "score": 0.0, "reason": "response_json_not_object"}
    missing_or_mismatched = [key for key, value in expected_json.items() if parsed.get(key) != value]
    passed = len(missing_or_mismatched) == 0
    return {
        "passed": passed,
        "score": 1.0 if passed else 0.0,
        "reason": "expected_subset_matched" if passed else "expected_subset_mismatch",
        "missing_or_mismatched": missing_or_mismatched,
    }


def _parse_response_json(response_text: str) -> dict | list | None:
    try:
        parsed = json.loads(response_text)
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, (dict, list)) else None


def _validate_capability_response(response_text: str) -> dict:
    parsed = _parse_response_json(response_text)
    if not isinstance(parsed, dict):
        raise ValueError("Capability response was not a JSON object")
    mismatched = [key for key, value in CAPABILITY_CHECK_EXPECTED.items() if parsed.get(key) != value]
    if mismatched:
        raise ValueError(f"Capability response failed the deterministic handshake: {', '.join(mismatched)}")
    return parsed


def get_health() -> dict:
    return {"status": "ok", "node_id": resolve_agent_node_id()}


def get_gpu_stats() -> list[dict]:
    try:
        result = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total,temperature.gpu",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            check=True,
        )
    except FileNotFoundError:
        # No nvidia-smi means no NVIDIA GPUs to report, which is a fact about
        # the host and not a collection failure. Raising here made every
        # CPU-only worker report an error, and an errored snapshot has its
        # model inventory discarded by the control plane.
        #
        # nvidia-smi present but failing is a different matter and still raises:
        # that is a driver or permission problem an operator needs to see.
        return []
    rows = []
    for line in result.stdout.strip().splitlines():
        if not line.strip():
            continue
        name, memory_total_mb, temperature_c = [part.strip() for part in line.split(",")]
        rows.append(
            {
                "name": name,
                "memory_total_mb": int(memory_total_mb),
                "temperature_c": int(temperature_c),
            }
        )
    return rows


def get_models() -> list[dict]:
    model_groups: list[list[dict]] = []
    for base_url in resolve_ollama_base_urls():
        response = httpx.get(f"{base_url}/api/tags", timeout=5.0)
        response.raise_for_status()
        model_groups.append(_parse_ollama_tags_payload(response.json()))
    return _merge_models(model_groups)


def get_runs() -> list[dict]:
    recent_capability_runs = list(RECENT_RUNS)
    active_model_runs = _active_model_runs()
    merged: dict[str, dict] = {run["run_id"]: run for run in recent_capability_runs}
    for run in active_model_runs:
        merged[run["run_id"]] = run
    return sorted(merged.values(), key=lambda run: run["started_at"], reverse=True)


def run_capability_check(model_name: str, *, prompt: str | None = None) -> dict:
    request_prompt = prompt or CAPABILITY_CHECK_PROMPT
    started_at = datetime.now(UTC)
    node_id = resolve_agent_node_id()
    payload = {
        "model": model_name,
        "prompt": request_prompt,
        "stream": False,
        "format": "json",
        "options": {
            "temperature": 0,
            "num_predict": 96,
        },
    }
    errors: list[dict] = []

    for base_url in resolve_ollama_base_urls():
        try:
            response = httpx.post(f"{base_url}/api/generate", json=payload, timeout=45.0)
            response.raise_for_status()
            body = response.json()
            response_text = _bounded_response_text(body.get("response", ""))
            response_json = _validate_capability_response(response_text)
            ended_at = datetime.now(UTC)
            return _record_run(
                {
                    "run_id": str(uuid4()),
                    "source_type": "inference",
                    "detail_type": "capability_check",
                    "source_id": f"capability-check:{node_id}:{model_name}",
                    "node_id": node_id,
                    "model_name": model_name,
                    "action_type": "infer",
                    "status": "success",
                    "started_at": started_at,
                    "ended_at": ended_at,
                    "duration_ms": int((ended_at - started_at).total_seconds() * 1000),
                    "summary": f"Capability check passed for {model_name} on {node_id}",
                    "metadata_json": {
                        "base_url": base_url,
                        "prompt": request_prompt,
                        "response_preview": response_text[:240],
                        "response_json": response_json,
                    },
                }
            )
        except Exception as exc:
            errors.append({"base_url": base_url, "error": str(exc)})

    ended_at = datetime.now(UTC)
    return _record_run(
        {
            "run_id": str(uuid4()),
            "source_type": "inference",
            "detail_type": "capability_check",
            "source_id": f"capability-check:{node_id}:{model_name}",
            "node_id": node_id,
            "model_name": model_name,
            "action_type": "infer",
            "status": "failed",
            "started_at": started_at,
            "ended_at": ended_at,
            "duration_ms": int((ended_at - started_at).total_seconds() * 1000),
            "summary": f"Capability check failed for {model_name} on {node_id}",
            "metadata_json": {
                "prompt": request_prompt,
                "errors": errors,
            },
        }
    )


def run_eval_attempt(model_name: str, *, prompt: str, expected_json: dict | None = None) -> dict:
    started_at = datetime.now(UTC)
    node_id = resolve_agent_node_id()
    payload = {
        "model": model_name,
        "prompt": prompt,
        "stream": False,
        "options": {
            "temperature": 0,
            "num_predict": _bounded_env_int(
                "VANTAGE_EVAL_NUM_PREDICT",
                DEFAULT_EVAL_NUM_PREDICT,
                minimum=16,
                maximum=4096,
            ),
        },
    }
    expected = expected_json or {}
    errors: list[dict] = []

    for base_url in resolve_ollama_base_urls():
        try:
            response = httpx.post(f"{base_url}/api/generate", json=payload, timeout=90.0)
            response.raise_for_status()
            response_text = _bounded_response_text(response.json().get("response", ""))
            score = _score_expected_json(response_text, expected)
            ended_at = datetime.now(UTC)
            return _record_run(
                {
                    "run_id": str(uuid4()),
                    "source_type": "eval",
                    "detail_type": "eval_attempt",
                    "source_id": f"eval-attempt:{node_id}:{model_name}",
                    "node_id": node_id,
                    "model_name": model_name,
                    "action_type": "eval",
                    "status": "success" if score.get("passed") is not False else "failed",
                    "started_at": started_at,
                    "ended_at": ended_at,
                    "duration_ms": int((ended_at - started_at).total_seconds() * 1000),
                    "summary": f"Eval attempt completed for {model_name} on {node_id}",
                    "metadata_json": {
                        "base_url": base_url,
                        "prompt": prompt,
                        "expected_json": expected,
                        "response_text": response_text,
                        "response_preview": response_text[:500],
                        "response_json": _parse_response_json(response_text),
                        "score": score,
                    },
                }
            )
        except Exception as exc:
            errors.append({"base_url": base_url, "error": str(exc)})

    ended_at = datetime.now(UTC)
    return _record_run(
        {
            "run_id": str(uuid4()),
            "source_type": "eval",
            "detail_type": "eval_attempt",
            "source_id": f"eval-attempt:{node_id}:{model_name}",
            "node_id": node_id,
            "model_name": model_name,
            "action_type": "eval",
            "status": "failed",
            "started_at": started_at,
            "ended_at": ended_at,
            "duration_ms": int((ended_at - started_at).total_seconds() * 1000),
            "summary": f"Eval attempt failed for {model_name} on {node_id}",
            "metadata_json": {
                "prompt": prompt,
                "expected_json": expected,
                "errors": errors,
            },
        }
    )
