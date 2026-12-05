// Eval Lab: suites, schedules, score history and intelligence presets.

import { apiFetch as fetch } from "./http";
import type {
  EvalIntelligencePresetRecord,
  EvalScheduleQueueRecord,
  EvalScheduleRecord,
  EvalScoreHistoryRecord,
  EvalSuiteRecord,
  RunRecord,
} from "./types";

export type EvalHistoryQuery = {
  window_days?: number;
  model_name?: string | null;
  node_id?: string | null;
  flakiness_min_rate?: number;
  failure_cluster_min_count?: number;
  recent_limit?: number;
};

function buildEvalHistorySearchParams(
  query: EvalHistoryQuery = {},
): URLSearchParams {
  const params = new URLSearchParams();
  if (query.window_days && query.window_days !== 30) {
    params.set("window_days", String(query.window_days));
  }
  if (query.model_name) {
    params.set("model_name", query.model_name);
  }
  if (query.node_id) {
    params.set("node_id", query.node_id);
  }
  if (
    query.flakiness_min_rate !== undefined &&
    query.flakiness_min_rate !== 0.2
  ) {
    params.set("flakiness_min_rate", String(query.flakiness_min_rate));
  }
  if (
    query.failure_cluster_min_count !== undefined &&
    query.failure_cluster_min_count !== 2
  ) {
    params.set(
      "failure_cluster_min_count",
      String(query.failure_cluster_min_count),
    );
  }
  if (query.recent_limit && query.recent_limit !== 20) {
    params.set("recent_limit", String(query.recent_limit));
  }
  return params;
}

export function buildEvalHistoryExportUrl(
  format: "csv" | "json",
  query: EvalHistoryQuery = {},
): string {
  const params = buildEvalHistorySearchParams(query);
  const suffix = params.toString();
  return `/api/evals/export.${format}${suffix ? `?${suffix}` : ""}`;
}

export async function fetchEvalSuites(): Promise<EvalSuiteRecord[]> {
  const response = await fetch("/api/evals/suites", {
    headers: {
      Accept: "application/json",
    },
  });

  if (!response.ok) {
    throw new Error(
      `Eval suites request failed with status ${response.status}`,
    );
  }

  return (await response.json()) as EvalSuiteRecord[];
}

export async function fetchEvalScoreHistory(
  query: EvalHistoryQuery = {},
): Promise<EvalScoreHistoryRecord> {
  const params = buildEvalHistorySearchParams(query);
  const suffix = params.toString();
  const response = await fetch(
    `/api/evals/score-history${suffix ? `?${suffix}` : ""}`,
    {
      headers: {
        Accept: "application/json",
      },
    },
  );

  if (!response.ok) {
    throw new Error(
      `Eval score history request failed with status ${response.status}`,
    );
  }

  return (await response.json()) as EvalScoreHistoryRecord;
}

export async function fetchEvalIntelligencePresets(): Promise<
  EvalIntelligencePresetRecord[]
> {
  const response = await fetch("/api/evals/intelligence-presets", {
    headers: {
      Accept: "application/json",
    },
  });

  if (!response.ok) {
    throw new Error(
      `Eval intelligence presets request failed with status ${response.status}`,
    );
  }

  const payload = (await response.json()) as
    | { presets?: EvalIntelligencePresetRecord[] }
    | EvalIntelligencePresetRecord[];
  const presets = Array.isArray(payload) ? payload : (payload.presets ?? []);
  return presets.filter(
    (preset): preset is EvalIntelligencePresetRecord =>
      typeof preset?.id === "string" &&
      typeof preset.name === "string" &&
      Boolean(preset.controls),
  );
}

export async function saveEvalIntelligencePreset(payload: {
  id?: string;
  name: string;
  controls: EvalIntelligencePresetRecord["controls"];
}): Promise<EvalIntelligencePresetRecord> {
  const response = await fetch("/api/evals/intelligence-presets", {
    method: "PUT",
    headers: {
      Accept: "application/json",
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    throw new Error(
      `Eval intelligence preset save failed with status ${response.status}`,
    );
  }

  return (await response.json()) as EvalIntelligencePresetRecord;
}

export async function deleteEvalIntelligencePreset(
  presetId: string,
): Promise<void> {
  const response = await fetch(
    `/api/evals/intelligence-presets/${encodeURIComponent(presetId)}`,
    {
      method: "DELETE",
      headers: {
        Accept: "application/json",
      },
    },
  );

  if (!response.ok) {
    throw new Error(
      `Eval intelligence preset delete failed with status ${response.status}`,
    );
  }
}

export async function fetchEvalSchedules(): Promise<EvalScheduleRecord[]> {
  const response = await fetch("/api/evals/schedules", {
    headers: {
      Accept: "application/json",
    },
  });

  if (!response.ok) {
    throw new Error(
      `Eval schedules request failed with status ${response.status}`,
    );
  }

  return (await response.json()) as EvalScheduleRecord[];
}

export async function createEvalAssistedSummary(payload: {
  model_name: string;
  node_id: string;
  filter_model_name?: string | null;
  filter_node_id?: string | null;
  window_days?: number;
  flakiness_min_rate?: number;
  failure_cluster_min_count?: number;
}): Promise<RunRecord> {
  const response = await fetch("/api/evals/assisted-summary", {
    method: "POST",
    headers: {
      Accept: "application/json",
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    throw new Error(
      `Eval assisted summary failed with status ${response.status}`,
    );
  }

  return (await response.json()) as RunRecord;
}

export async function createEvalSuite(payload: {
  name: string;
  description: string;
}): Promise<EvalSuiteRecord> {
  const response = await fetch("/api/evals/suites", {
    method: "POST",
    headers: {
      Accept: "application/json",
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    throw new Error(
      `Eval suite creation failed with status ${response.status}`,
    );
  }

  return (await response.json()) as EvalSuiteRecord;
}

export async function installStarterEvalSuite(): Promise<EvalSuiteRecord> {
  const response = await fetch("/api/evals/starter-suite", {
    method: "POST",
    headers: {
      Accept: "application/json",
    },
  });

  if (!response.ok) {
    throw new Error(
      `Starter eval suite installation failed with status ${response.status}`,
    );
  }

  return (await response.json()) as EvalSuiteRecord;
}

export async function updateEvalSuite(
  suiteId: string,
  payload: { name?: string; description?: string },
): Promise<EvalSuiteRecord> {
  const response = await fetch(
    `/api/evals/suites/${encodeURIComponent(suiteId)}`,
    {
      method: "PATCH",
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
    },
  );

  if (!response.ok) {
    throw new Error(`Eval suite update failed with status ${response.status}`);
  }

  return (await response.json()) as EvalSuiteRecord;
}

export async function duplicateEvalSuite(
  suiteId: string,
): Promise<EvalSuiteRecord> {
  const response = await fetch(
    `/api/evals/suites/${encodeURIComponent(suiteId)}/duplicate`,
    {
      method: "POST",
      headers: {
        Accept: "application/json",
      },
    },
  );

  if (!response.ok) {
    throw new Error(
      `Eval suite duplication failed with status ${response.status}`,
    );
  }

  return (await response.json()) as EvalSuiteRecord;
}

export async function importEvalSuite(
  payload: Record<string, unknown>,
): Promise<EvalSuiteRecord> {
  const response = await fetch("/api/evals/suites/import", {
    method: "POST",
    headers: {
      Accept: "application/json",
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    throw new Error(`Eval suite import failed with status ${response.status}`);
  }

  return (await response.json()) as EvalSuiteRecord;
}

export async function createEvalSchedule(payload: {
  suite_id: string;
  model_name: string;
  node_id: string;
  interval_minutes: number;
  enabled: boolean;
  auto_execute: boolean;
}): Promise<EvalScheduleRecord> {
  const response = await fetch("/api/evals/schedules", {
    method: "POST",
    headers: {
      Accept: "application/json",
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    throw new Error(
      `Eval schedule creation failed with status ${response.status}`,
    );
  }

  return (await response.json()) as EvalScheduleRecord;
}

export async function updateEvalSchedule(
  scheduleId: string,
  payload: {
    enabled?: boolean;
    auto_execute?: boolean;
    model_name?: string;
    node_id?: string;
    interval_minutes?: number;
  },
): Promise<EvalScheduleRecord> {
  const response = await fetch(
    `/api/evals/schedules/${encodeURIComponent(scheduleId)}`,
    {
      method: "PATCH",
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
    },
  );

  if (!response.ok) {
    throw new Error(
      `Eval schedule update failed with status ${response.status}`,
    );
  }

  return (await response.json()) as EvalScheduleRecord;
}

export async function deleteEvalSchedule(scheduleId: string): Promise<void> {
  const response = await fetch(
    `/api/evals/schedules/${encodeURIComponent(scheduleId)}`,
    {
      method: "DELETE",
      headers: {
        Accept: "application/json",
      },
    },
  );

  if (!response.ok) {
    throw new Error(
      `Eval schedule deletion failed with status ${response.status}`,
    );
  }
}

export async function queueEvalScheduleNow(
  scheduleId: string,
): Promise<EvalScheduleQueueRecord> {
  const response = await fetch(
    `/api/evals/schedules/${encodeURIComponent(scheduleId)}/queue-now`,
    {
      method: "POST",
      headers: {
        Accept: "application/json",
      },
    },
  );

  if (!response.ok) {
    throw new Error(
      `Eval schedule queue-now failed with status ${response.status}`,
    );
  }

  return (await response.json()) as EvalScheduleQueueRecord;
}

export async function deleteEvalSuite(suiteId: string): Promise<void> {
  const response = await fetch(
    `/api/evals/suites/${encodeURIComponent(suiteId)}`,
    {
      method: "DELETE",
      headers: {
        Accept: "application/json",
      },
    },
  );

  if (!response.ok) {
    throw new Error(
      `Eval suite deletion failed with status ${response.status}`,
    );
  }
}
