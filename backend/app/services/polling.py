from datetime import UTC, datetime


def normalize_snapshot(raw: dict) -> dict:
    return {
        "node_id": raw["node_id"],
        "captured_at": raw.get("captured_at", datetime.now(UTC)),
        "gpu_json": raw.get("gpu_json", []),
        "cpu_json": raw.get("cpu_json", {}),
        "memory_json": raw.get("memory_json", {}),
        "ollama_json": raw.get("ollama_json", {}),
    }


def classify_health(snapshot: dict) -> str:
    ollama_json = snapshot["ollama_json"]
    if ollama_json.get("status", "ok") == "error":
        return "degraded"

    # A collector can fail without making the model list untrustworthy: a GPU
    # probe on a host with no NVIDIA tooling is the common case. The inventory
    # is kept in that situation, but the node is not fully healthy and must not
    # be presented as though it were, or a broken driver would stop degrading
    # the node and routing would stop excluding it.
    #
    # So the two questions are answered separately. `status` says whether the
    # model list can be trusted; this says whether everything the node was
    # asked for actually answered.
    if ollama_json.get("errors"):
        return "degraded"

    return "healthy"


def extract_model_placements(node_id: str, ollama_payload: dict) -> list[dict]:
    placements = []
    for model in ollama_payload.get("models", []):
        placements.append(
            {
                "node_id": node_id,
                "model_name": model["name"],
                "model_digest": model.get("digest"),
                "available": True,
            }
        )
    return placements
