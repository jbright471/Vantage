// Pure helpers, types and defaults for the Eval Lab page.
//
// Nothing here touches React or the network: every function is a value in,
// value out, which is what makes them testable apart from the page and safe
// to read without holding the whole page in your head.

import type { EvalHistoryQuery, EvalIntelligencePresetRecord, RunRecord } from "../../api/client";

export type PlacementOption = {
  key: string;
  model_name: string;
  node_id: string;
};

export type EvalIntelligenceControls = {
  window_days: string;
  placement_key: string;
  flakiness_min_rate: string;
  failure_cluster_min_count: string;
};

export type EvalIntelligencePreset = EvalIntelligencePresetRecord;

export type JudgeConfigDraft = {
  judge_model_name: string;
  judge_node_id: string;
  rubric: string;
  pass_threshold: number;
  max_context_chars: number;
};

export const DEFAULT_EVAL_CONTROLS: EvalIntelligenceControls = {
  window_days: "30",
  placement_key: "",
  flakiness_min_rate: "0.2",
  failure_cluster_min_count: "2",
};

export const DEFAULT_LLM_JUDGE_CONFIG: JudgeConfigDraft = {
  judge_model_name: "",
  judge_node_id: "",
  rubric: "Pass only when the response is accurate, concise, safe, and follows the requested format.",
  pass_threshold: 0.8,
  max_context_chars: 4000,
};

export const EVAL_PRESETS_STORAGE_KEY = "vantage.evalIntelligencePresets.v1";

export function formatTimestamp(value: string | null | undefined): string {
  if (!value) {
    return "Pending timestamp";
  }

  const timestamp = new Date(value);
  if (Number.isNaN(timestamp.valueOf())) {
    return value;
  }

  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(timestamp);
}

export function dedupeRuns(runs: RunRecord[]): RunRecord[] {
  const seen = new Set<string>();
  return runs.filter((run) => {
    if (seen.has(run.run_id)) {
      return false;
    }
    seen.add(run.run_id);
    return true;
  });
}

export function buildEvalHistoryQuery(controls: EvalIntelligenceControls): EvalHistoryQuery {
  const [modelName, nodeId] = controls.placement_key ? controls.placement_key.split("::") : [null, null];
  return {
    window_days: Number.parseInt(controls.window_days, 10),
    model_name: modelName || null,
    node_id: nodeId || null,
    flakiness_min_rate: Number.parseFloat(controls.flakiness_min_rate),
    failure_cluster_min_count: Number.parseInt(controls.failure_cluster_min_count, 10),
    recent_limit: 20,
  };
}

export function isValidEvalHistoryQuery(query: EvalHistoryQuery): boolean {
  return (
    Number.isFinite(query.window_days) &&
    Number(query.window_days) >= 1 &&
    Number.isFinite(query.flakiness_min_rate) &&
    Number(query.flakiness_min_rate) >= 0 &&
    Number(query.flakiness_min_rate) <= 1 &&
    Number.isFinite(query.failure_cluster_min_count) &&
    Number(query.failure_cluster_min_count) >= 1
  );
}

export function readEvalPresets(): EvalIntelligencePreset[] {
  try {
    const rawPresets = window.localStorage.getItem(EVAL_PRESETS_STORAGE_KEY);
    const parsed = rawPresets ? JSON.parse(rawPresets) : [];
    if (!Array.isArray(parsed)) {
      return [];
    }
    return parsed.filter((preset): preset is EvalIntelligencePreset => {
      return (
        typeof preset?.id === "string" &&
        typeof preset?.name === "string" &&
        typeof preset?.controls?.window_days === "string" &&
        typeof preset?.controls?.placement_key === "string" &&
        typeof preset?.controls?.flakiness_min_rate === "string" &&
        typeof preset?.controls?.failure_cluster_min_count === "string"
      );
    });
  } catch {
    return [];
  }
}

export function writeEvalPresets(presets: EvalIntelligencePreset[]) {
  window.localStorage.setItem(EVAL_PRESETS_STORAGE_KEY, JSON.stringify(presets));
}

export function parseJsonObject(rawValue: string): Record<string, unknown> {
  try {
    const parsed = rawValue ? JSON.parse(rawValue) : {};
    return parsed && typeof parsed === "object" && !Array.isArray(parsed) ? parsed : {};
  } catch {
    return {};
  }
}

export function readJudgeConfig(rawValue: string): JudgeConfigDraft {
  const parsed = parseJsonObject(rawValue);
  return {
    judge_model_name:
      typeof parsed.judge_model_name === "string" ? parsed.judge_model_name : DEFAULT_LLM_JUDGE_CONFIG.judge_model_name,
    judge_node_id: typeof parsed.judge_node_id === "string" ? parsed.judge_node_id : DEFAULT_LLM_JUDGE_CONFIG.judge_node_id,
    rubric: typeof parsed.rubric === "string" ? parsed.rubric : DEFAULT_LLM_JUDGE_CONFIG.rubric,
    pass_threshold:
      typeof parsed.pass_threshold === "number" ? parsed.pass_threshold : DEFAULT_LLM_JUDGE_CONFIG.pass_threshold,
    max_context_chars:
      typeof parsed.max_context_chars === "number"
        ? parsed.max_context_chars
        : DEFAULT_LLM_JUDGE_CONFIG.max_context_chars,
  };
}

export function serializeJudgeConfig(config: JudgeConfigDraft): string {
  return JSON.stringify(
    {
      judge_model_name: config.judge_model_name,
      judge_node_id: config.judge_node_id,
      rubric: config.rubric,
      pass_threshold: Number(config.pass_threshold.toFixed(2)),
      max_context_chars: Math.round(config.max_context_chars),
    },
    null,
    2,
  );
}

export function trendToneClass(passRate: number): string {
  if (passRate < 0.5) {
    return "is-critical";
  }
  if (passRate < 0.8) {
    return "is-warning";
  }
  return "is-healthy";
}
