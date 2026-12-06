// Shapes the control plane returns. Kept apart from the calls so a reader
// can see the data model without reading thirty fetch wrappers.

export type GpuStat = {
  name: string;
  memory_total_mb: number;
  temperature_c: number;
};

export type OllamaErrorRecord = {
  source?: string;
  base_url?: string;
  error: string;
};

export type NodeRecord = {
  node_id: string;
  display_name: string;
  base_url: string;
  role: string;
  enabled: boolean;
  created_from: string;
  observed_status: string;
  freshness: string;
  last_seen_at: string | null;
  gpu_stats: GpuStat[];
  cpu_usage_percent: number | null;
  memory_used_mb: number | null;
  ollama_status: string | null;
  ollama_errors: OllamaErrorRecord[];
  model_count: number;
};

export type RunRecord = {
  run_id: string;
  summary: string;
  status: string;
  source_type?: string;
  detail_type?: string;
  node_id: string | null;
  started_at: string | null;
  ended_at?: string | null;
  duration_ms?: number | null;
  model_name?: string | null;
  action_type?: string | null;
  metadata_json?: Record<string, unknown>;
};

export type ActionRunRecord = RunRecord & {
  idempotency_key: string | null;
};

export type ModelPlacementRecord = {
  node_id: string;
  model_digest: string | null;
  available: boolean;
};

export type ModelRecord = {
  model_name: string;
  placements: string[];
  placement_details: ModelPlacementRecord[];
};

export type RoutingRuleRecord = {
  rule_id: string;
  priority_class: string;
  model_name: string | null;
  enabled: boolean;
  allow_degraded: boolean;
  allow_stale: boolean;
  allow_unreachable: boolean;
  minimum_eval_pass_rate: number | null;
  preferred_nodes: string[];
};

export type RoutingRulePayload = {
  rule_id: string;
  priority_class: string;
  model_name?: string | null;
  preferred_nodes: string[];
  enabled?: boolean;
  allow_degraded?: boolean;
  allow_stale?: boolean;
  allow_unreachable?: boolean;
  minimum_eval_pass_rate?: number | null;
};

export type RoutingRulePatch = Partial<Omit<RoutingRulePayload, "rule_id">>;

export type RoutingHistoryRecord = {
  history_id: number;
  rule_id: string;
  action_type: string;
  changed_at: string;
  summary: string;
  before_json: Record<string, unknown> | null;
  after_json: Record<string, unknown> | null;
};

export type RoutingSimulationDecision = {
  node_id: string;
  display_name: string;
  decision: "selected" | "skipped" | "rejected";
  observed_status: string;
  freshness: string;
  signal_age_seconds: number | null;
  model_available: boolean | null;
  eval_pass_rate: number | null;
  reasons: string[];
};

export type RoutingSimulationRecord = {
  rule_id: string;
  priority_class: string;
  model_name: string | null;
  candidate_order: string[];
  selected_node: string | null;
  decisions: RoutingSimulationDecision[];
  warnings: string[];
  policy?: {
    allow_degraded: boolean;
    allow_stale: boolean;
    allow_unreachable: boolean;
    minimum_eval_pass_rate: number | null;
  };
};

export type EvalCaseRecord = {
  case_id: string;
  name: string;
  prompt: string;
  expected_json: Record<string, unknown>;
  score_type: string;
  score_config_json: Record<string, unknown>;
  sort_order: number;
};

export type EvalSuiteRecord = {
  suite_id: string;
  name: string;
  description: string;
  created_at: string;
  metadata_json: Record<string, unknown>;
  case_count: number;
  cases: EvalCaseRecord[];
};

export type EvalAttemptRecord = {
  attempt_id: string;
  suite_id: string;
  suite_name: string;
  model_name: string;
  node_id: string;
  run_count: number;
  runs: RunRecord[];
};

export type EvalBatchExecuteRecord = {
  attempt_id: string;
  runs_executed: number;
  runs: RunRecord[];
};

export type EvalScheduleQueueRecord = EvalAttemptRecord & {
  schedule: EvalScheduleRecord | null;
};

export type EvalScheduleRecord = {
  schedule_id: string;
  suite_id: string;
  suite_name: string | null;
  model_name: string;
  node_id: string;
  interval_minutes: number;
  enabled: boolean;
  auto_execute: boolean;
  created_at: string;
  updated_at: string;
  next_run_at: string;
  last_queued_at: string | null;
  metadata_json: Record<string, unknown>;
};

export type EvalScoreAggregate = {
  run_count: number;
  passed_count: number;
  failed_count: number;
  pass_rate: number;
  latest_started_at: string | null;
  model_name?: string;
  node_id?: string;
  suite_id?: string;
  suite_name?: string;
  case_id?: string;
  case_name?: string;
};

export type EvalScoreRunRecord = {
  run_id: string;
  suite_id: string;
  suite_name: string;
  case_id: string;
  case_name: string;
  model_name: string;
  node_id: string;
  status: string;
  passed: boolean;
  score: number | null;
  reason?: string | null;
  missing_or_mismatched?: string[];
  response_preview?: string;
  response_json?: unknown;
  started_at: string;
  duration_ms: number | null;
  score_type?: string;
  model_digest?: string | null;
};

export type EvalRegressionRecord = {
  suite_id: string;
  suite_name: string;
  model_name: string;
  node_id: string;
  minimum_pass_rate: number;
  current_pass_rate: number;
};

export type EvalTrendRecord = {
  bucket: string;
  model_name: string;
  node_id: string;
  run_count: number;
  passed_count: number;
  failed_count: number;
  pass_rate: number;
  avg_duration_ms: number | null;
};

export type EvalFailureClusterRecord = {
  reason: string;
  missing_or_mismatched: string[];
  run_count: number;
  latest_started_at: string | null;
  example_case: string;
  example_suite: string;
};

export type EvalIntelligencePresetRecord = {
  id: string;
  name: string;
  controls: {
    window_days: string;
    placement_key: string;
    flakiness_min_rate: string;
    failure_cluster_min_count: string;
  };
  storage?: string;
  created_at?: string;
  updated_at?: string;
};

export type EvalScheduleHealthRecord = {
  schedule_id: string;
  suite_id: string;
  model_name: string;
  node_id: string;
  enabled: boolean;
  auto_execute: boolean;
  next_run_at: string;
  last_queued_at: string | null;
  last_runs_executed: number;
  last_runs_failed: number;
  status: string;
};

export type EvalScoreHistoryRecord = {
  total_runs: number;
  placements: EvalScoreAggregate[];
  suites: EvalScoreAggregate[];
  cases: EvalScoreAggregate[];
  recent_runs: EvalScoreRunRecord[];
  regressions?: EvalRegressionRecord[];
  trends?: EvalTrendRecord[];
  flaky_cases?: (EvalScoreAggregate & { flakiness_rate: number })[];
  failure_clusters?: EvalFailureClusterRecord[];
  model_reports?: EvalScoreAggregate[];
  schedule_health?: EvalScheduleHealthRecord[];
  filters?: {
    window_days: number;
    model_name: string | null;
    node_id: string | null;
    recent_limit: number;
  };
  thresholds?: {
    flakiness_min_rate: number;
    failure_cluster_min_count: number;
  };
  operator_summary?: {
    headline: string;
    regression_count: number;
    flaky_case_count: number;
    failure_cluster_count: number;
  };
};

export type IntegrationHealthRecord = {
  format: string;
  external_api_token_configured: boolean;
  webhook_allowed_hosts_configured: boolean;
  configured_targets: Record<string, boolean>;
  last_dispatch: null | {
    adapter?: string;
    event_count?: number;
    status_code?: number;
    dispatched_at?: string;
  };
  security_event_counters: Array<{
    event_type: string;
    node_id: string | null;
    count: number;
    last_seen_at: string;
  }>;
};

export type WarningRecord = {
  warning_id: string;
  warning_type: string;
  severity: string;
  node_id: string | null;
  status?: string;
  summary: string;
};

export async function createEvalCase(
  suiteId: string,
  payload: {
    name: string;
    prompt: string;
    expected_json: Record<string, unknown>;
    score_type?: string;
    score_config_json?: Record<string, unknown>;
  },
): Promise<EvalSuiteRecord> {
  const response = await fetch(
    `/api/evals/suites/${encodeURIComponent(suiteId)}/cases`,
    {
      method: "POST",
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
    },
  );

  if (!response.ok) {
    throw new Error(`Eval case creation failed with status ${response.status}`);
  }

  return (await response.json()) as EvalSuiteRecord;
}

export async function updateEvalCase(
  suiteId: string,
  caseId: string,
  payload: {
    name?: string;
    prompt?: string;
    expected_json?: Record<string, unknown>;
    score_type?: string;
    score_config_json?: Record<string, unknown>;
    sort_order?: number;
  },
): Promise<EvalSuiteRecord> {
  const response = await fetch(
    `/api/evals/suites/${encodeURIComponent(suiteId)}/cases/${encodeURIComponent(caseId)}`,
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
    throw new Error(`Eval case update failed with status ${response.status}`);
  }

  return (await response.json()) as EvalSuiteRecord;
}

export async function duplicateEvalCase(
  suiteId: string,
  caseId: string,
): Promise<EvalSuiteRecord> {
  const response = await fetch(
    `/api/evals/suites/${encodeURIComponent(suiteId)}/cases/${encodeURIComponent(caseId)}/duplicate`,
    {
      method: "POST",
      headers: {
        Accept: "application/json",
      },
    },
  );

  if (!response.ok) {
    throw new Error(
      `Eval case duplication failed with status ${response.status}`,
    );
  }

  return (await response.json()) as EvalSuiteRecord;
}

export async function deleteEvalCase(
  suiteId: string,
  caseId: string,
): Promise<EvalSuiteRecord> {
  const response = await fetch(
    `/api/evals/suites/${encodeURIComponent(suiteId)}/cases/${encodeURIComponent(caseId)}`,
    {
      method: "DELETE",
      headers: {
        Accept: "application/json",
      },
    },
  );

  if (!response.ok) {
    throw new Error(`Eval case deletion failed with status ${response.status}`);
  }

  return (await response.json()) as EvalSuiteRecord;
}

export async function queueEvalAttempt(
  suiteId: string,
  payload: { model_name: string; node_id: string },
): Promise<EvalAttemptRecord> {
  const response = await fetch(
    `/api/evals/suites/${encodeURIComponent(suiteId)}/attempts`,
    {
      method: "POST",
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
    },
  );

  if (!response.ok) {
    throw new Error(
      `Eval attempt queueing failed with status ${response.status}`,
    );
  }

  return (await response.json()) as EvalAttemptRecord;
}

export async function executeEvalAttemptBatch(
  attemptId: string,
): Promise<EvalBatchExecuteRecord> {
  const response = await fetch(
    `/api/evals/attempts/${encodeURIComponent(attemptId)}/execute`,
    {
      method: "POST",
      headers: {
        Accept: "application/json",
      },
    },
  );

  if (!response.ok) {
    throw new Error(
      `Eval attempt batch execution failed with status ${response.status}`,
    );
  }

  return (await response.json()) as EvalBatchExecuteRecord;
}

export async function createEvalBaseline(payload: {
  suite_id: string;
  model_name: string;
  node_id: string;
  minimum_pass_rate: number;
}): Promise<Record<string, unknown>> {
  const response = await fetch(
    `/api/evals/suites/${encodeURIComponent(payload.suite_id)}/baseline`,
    {
      method: "POST",
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        model_name: payload.model_name,
        node_id: payload.node_id,
        minimum_pass_rate: payload.minimum_pass_rate,
      }),
    },
  );

  if (!response.ok) {
    throw new Error(
      `Eval baseline creation failed with status ${response.status}`,
    );
  }

  return (await response.json()) as Record<string, unknown>;
}

export async function executeEvalRun(runId: string): Promise<RunRecord> {
  const response = await fetch(
    `/api/evals/runs/${encodeURIComponent(runId)}/execute`,
    {
      method: "POST",
      headers: {
        Accept: "application/json",
      },
    },
  );

  if (!response.ok) {
    throw new Error(`Eval run execution failed with status ${response.status}`);
  }

  return (await response.json()) as RunRecord;
}
