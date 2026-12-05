// Routing rules and dry-run simulation.

import { apiFetch as fetch } from "./http";
import type {
  RoutingHistoryRecord,
  RoutingRulePatch,
  RoutingRulePayload,
  RoutingRuleRecord,
  RoutingSimulationRecord,
} from "./types";

export async function simulateRoutingRule(
  ruleId: string,
  preferredNodes: string[],
): Promise<RoutingSimulationRecord> {
  const response = await fetch(
    `/api/routing/${encodeURIComponent(ruleId)}/dry-run`,
    {
      method: "POST",
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        preferred_nodes: preferredNodes,
      }),
    },
  );

  if (!response.ok) {
    throw new Error(`Routing dry-run failed with status ${response.status}`);
  }

  return (await response.json()) as RoutingSimulationRecord;
}

export async function createRoutingRule(
  payload: RoutingRulePayload,
): Promise<RoutingRuleRecord> {
  const response = await fetch("/api/routing", {
    method: "POST",
    headers: {
      Accept: "application/json",
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    throw new Error(
      `Routing rule creation failed with status ${response.status}`,
    );
  }

  return (await response.json()) as RoutingRuleRecord;
}

export async function updateRoutingRule(
  ruleId: string,
  preferredNodes: string[],
): Promise<RoutingRuleRecord> {
  const response = await fetch(`/api/routing/${encodeURIComponent(ruleId)}`, {
    method: "PUT",
    headers: {
      Accept: "application/json",
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      preferred_nodes: preferredNodes,
    }),
  });

  if (!response.ok) {
    throw new Error(`Routing update failed with status ${response.status}`);
  }

  return (await response.json()) as RoutingRuleRecord;
}

export async function patchRoutingRule(
  ruleId: string,
  payload: RoutingRulePatch,
): Promise<RoutingRuleRecord> {
  const response = await fetch(`/api/routing/${encodeURIComponent(ruleId)}`, {
    method: "PATCH",
    headers: {
      Accept: "application/json",
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    throw new Error(
      `Routing rule update failed with status ${response.status}`,
    );
  }

  return (await response.json()) as RoutingRuleRecord;
}

export async function deleteRoutingRule(
  ruleId: string,
): Promise<{ rule_id: string; deleted: boolean }> {
  const response = await fetch(`/api/routing/${encodeURIComponent(ruleId)}`, {
    method: "DELETE",
    headers: {
      Accept: "application/json",
    },
  });

  if (!response.ok) {
    throw new Error(
      `Routing rule deletion failed with status ${response.status}`,
    );
  }

  return (await response.json()) as { rule_id: string; deleted: boolean };
}

export async function fetchRoutingHistory(
  ruleId: string,
): Promise<RoutingHistoryRecord[]> {
  const response = await fetch(
    `/api/routing/${encodeURIComponent(ruleId)}/history`,
    {
      headers: {
        Accept: "application/json",
      },
    },
  );

  if (!response.ok) {
    throw new Error(
      `Routing history request failed with status ${response.status}`,
    );
  }

  return (await response.json()) as RoutingHistoryRecord[];
}
