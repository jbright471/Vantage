// The chart-controls panel above the Eval Lab's score history.
//
// Presentational: it owns no state and performs no requests. Every value and
// every callback arrives as a prop, so what it can do is visible in its
// signature rather than buried in the page.

import type { Dispatch, FormEvent, SetStateAction } from "react";

import type {
  EvalHistoryQuery,
  EvalScoreHistoryRecord,
} from "../../api/client";
import type {
  EvalIntelligenceControls,
  EvalIntelligencePreset,
  PlacementOption,
} from "./evalsHelpers";

type EvalIntelligencePanelProps = {
  evalControls: EvalIntelligenceControls;
  setEvalControls: Dispatch<SetStateAction<EvalIntelligenceControls>>;
  placementOptions: PlacementOption[];
  evalPresets: EvalIntelligencePreset[];
  selectedPresetId: string;
  setSelectedPresetId: Dispatch<SetStateAction<string>>;
  scoreHistory: EvalScoreHistoryRecord | null;
  activeEvalQuery: EvalHistoryQuery;
  mutationState: "idle" | "saving" | "error";
  onApplyControls: (event: FormEvent<HTMLFormElement>) => void;
  onSavePreset: () => void;
  onApplyPreset: () => void;
  onDeletePreset: () => void;
};

export function EvalIntelligencePanel({
  evalControls,
  setEvalControls,
  placementOptions,
  evalPresets,
  selectedPresetId,
  setSelectedPresetId,
  scoreHistory,
  activeEvalQuery,
  mutationState,
  onApplyControls,
  onSavePreset,
  onApplyPreset,
  onDeletePreset,
}: EvalIntelligencePanelProps) {
  return (
    <form
      id="eval-intelligence"
      className="eval-control-panel"
      onSubmit={onApplyControls}
    >
      <div>
        <p className="section-kicker">Chart controls</p>
        <h3>Eval intelligence window</h3>
        <p>
          Tune the pass-rate window, placement scope, flakiness sensitivity, and
          failure-cluster size used by charts, exports, and assisted summaries.
        </p>
      </div>
      <div className="eval-control-grid">
        <label>
          Time window
          <select
            name="eval-window-days"
            autoComplete="off"
            value={evalControls.window_days}
            onChange={(event) =>
              setEvalControls((current) => ({
                ...current,
                window_days: event.target.value,
              }))
            }
          >
            <option value="7">Last 7 days</option>
            <option value="30">Last 30 days</option>
            <option value="90">Last 90 days</option>
            <option value="365">Last 365 days</option>
          </select>
        </label>
        <label>
          Placement filter
          <select
            name="eval-placement-filter"
            autoComplete="off"
            value={evalControls.placement_key}
            onChange={(event) =>
              setEvalControls((current) => ({
                ...current,
                placement_key: event.target.value,
              }))
            }
          >
            <option value="">All model placements</option>
            {placementOptions.map((placement) => (
              <option key={placement.key} value={placement.key}>
                {placement.model_name} / {placement.node_id}
              </option>
            ))}
          </select>
        </label>
        <label>
          Flakiness sensitivity
          <select
            name="eval-flakiness-sensitivity"
            autoComplete="off"
            value={evalControls.flakiness_min_rate}
            onChange={(event) =>
              setEvalControls((current) => ({
                ...current,
                flakiness_min_rate: event.target.value,
              }))
            }
          >
            <option value="0.1">Sensitive: 10%</option>
            <option value="0.2">Balanced: 20%</option>
            <option value="0.35">Conservative: 35%</option>
          </select>
        </label>
        <label>
          Failure cluster minimum
          <input
            name="eval-failure-cluster-minimum"
            autoComplete="off"
            type="number"
            min="1"
            max="100"
            value={evalControls.failure_cluster_min_count}
            onChange={(event) =>
              setEvalControls((current) => ({
                ...current,
                failure_cluster_min_count: event.target.value,
              }))
            }
          />
        </label>
      </div>
      <div className="eval-preset-row">
        <label>
          Saved preset
          <select
            name="eval-saved-preset"
            autoComplete="off"
            value={selectedPresetId}
            onChange={(event) => setSelectedPresetId(event.target.value)}
            aria-label="Saved preset"
          >
            <option value="">No preset selected</option>
            {evalPresets.map((preset) => (
              <option key={preset.id} value={preset.id}>
                {preset.name}
              </option>
            ))}
          </select>
        </label>
        <div className="button-row">
          <button
            type="button"
            className="text-action-button"
            onClick={onSavePreset}
          >
            Save preset
          </button>
          <button
            type="button"
            className="text-action-button"
            disabled={!selectedPresetId}
            onClick={onApplyPreset}
          >
            Apply preset
          </button>
          <button
            type="button"
            className="text-action-button is-danger"
            disabled={!selectedPresetId}
            onClick={onDeletePreset}
          >
            Delete preset
          </button>
        </div>
      </div>
      <div className="eval-control-footer">
        <div className="state-token-row">
          <span className="state-token">
            {scoreHistory?.filters?.window_days ?? activeEvalQuery.window_days}d
            window
          </span>
          <span className="state-token">
            {scoreHistory?.filters?.model_name && scoreHistory.filters.node_id
              ? `${scoreHistory.filters.model_name} / ${scoreHistory.filters.node_id}`
              : "all placements"}
          </span>
          <span className="state-token">
            flaky {" >= "}{" "}
            {Math.round(
              (scoreHistory?.thresholds?.flakiness_min_rate ?? 0.2) * 100,
            )}
            %
          </span>
          <span className="state-token">
            clusters {" >= "}{" "}
            {scoreHistory?.thresholds?.failure_cluster_min_count ?? 2}
          </span>
        </div>
        <button
          type="submit"
          className="action-button"
          disabled={mutationState === "saving"}
        >
          Apply controls
        </button>
      </div>
    </form>
  );
}
