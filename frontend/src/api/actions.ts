// Operator actions. Each one becomes a durable Run record server-side.

import { apiFetch as fetch } from "./http";
import type { ActionRunRecord, RunRecord, WarningRecord } from "./types";

export async function submitRefreshNode(
  nodeId: string,
): Promise<ActionRunRecord> {
  const response = await fetch(
    `/api/actions/refresh-node/${encodeURIComponent(nodeId)}`,
    {
      method: "POST",
      headers: {
        Accept: "application/json",
      },
    },
  );

  if (!response.ok) {
    throw new Error(`Refresh request failed with status ${response.status}`);
  }

  return (await response.json()) as ActionRunRecord;
}

export async function setNodeEnabled(
  nodeId: string,
  enabled: boolean,
): Promise<ActionRunRecord> {
  const response = await fetch(
    `/api/actions/nodes/${encodeURIComponent(nodeId)}/enabled`,
    {
      method: "PATCH",
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ enabled }),
    },
  );

  if (!response.ok) {
    throw new Error(
      `Node ${enabled ? "re-enable" : "quarantine"} failed with status ${response.status}`,
    );
  }

  return (await response.json()) as ActionRunRecord;
}

export async function setLocalOllamaEndpointDisabled(
  nodeId: string,
  endpointUrl: string,
  disabled: boolean,
): Promise<ActionRunRecord> {
  const response = await fetch(
    `/api/actions/nodes/${encodeURIComponent(nodeId)}/local-ollama-endpoint`,
    {
      method: "PATCH",
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        endpoint_url: endpointUrl,
        disabled,
      }),
    },
  );

  if (!response.ok) {
    throw new Error(
      `Local Ollama endpoint update failed with status ${response.status}`,
    );
  }

  return (await response.json()) as ActionRunRecord;
}

export async function submitCapabilityCheck(
  modelName: string,
  nodeId: string,
): Promise<RunRecord> {
  const response = await fetch("/api/models/capability-check", {
    method: "POST",
    headers: {
      Accept: "application/json",
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      model_name: modelName,
      node_id: nodeId,
    }),
  });

  if (!response.ok) {
    throw new Error(`Capability check failed with status ${response.status}`);
  }

  return (await response.json()) as RunRecord;
}

export async function acknowledgeWarning(
  warningId: string,
): Promise<WarningRecord & { run_id: string }> {
  const response = await fetch(
    `/api/warnings/${encodeURIComponent(warningId)}/acknowledge`,
    {
      method: "PATCH",
      headers: {
        Accept: "application/json",
      },
    },
  );

  if (!response.ok) {
    throw new Error(
      `Warning acknowledgement failed with status ${response.status}`,
    );
  }

  return (await response.json()) as WarningRecord & { run_id: string };
}
