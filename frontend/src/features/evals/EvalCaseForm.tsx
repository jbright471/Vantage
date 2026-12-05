// The prompt-case authoring form, including the guided LLM-judge controls.
//
// Presentational: state and submission stay with the page, so this file can be
// read for what the operator sees without tracing a request through it.

import type { Dispatch, FormEvent, SetStateAction } from "react";

import type { EvalSuiteRecord } from "../../api/client";
import type { JudgeConfigDraft, PlacementOption } from "./evalsHelpers";

export type EvalCaseFormState = {
  suite_id: string;
  name: string;
  prompt: string;
  expected_json: string;
  score_type: string;
  score_config_json: string;
};

type EvalCaseFormProps = {
  caseForm: EvalCaseFormState;
  setCaseForm: Dispatch<SetStateAction<EvalCaseFormState>>;
  suites: EvalSuiteRecord[];
  placementOptions: PlacementOption[];
  judgeConfig: JudgeConfigDraft;
  judgePlacementKey: string;
  judgeConfigIsComplete: boolean;
  updateJudgeConfig: (patch: Partial<JudgeConfigDraft>) => void;
  onScoreTypeChange: (nextScoreType: string) => void;
  mutationState: "idle" | "saving" | "error";
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
};

export function EvalCaseForm({
  caseForm,
  setCaseForm,
  suites,
  placementOptions,
  judgeConfig,
  judgePlacementKey,
  judgeConfigIsComplete,
  updateJudgeConfig,
  onScoreTypeChange,
  mutationState,
  onSubmit,
}: EvalCaseFormProps) {
  return (
    <form className="eval-form is-setup" autoComplete="off" onSubmit={onSubmit}>
      <div>
        <p className="info-kicker">Prompt case</p>
        <h3>Add case</h3>
      </div>
      <label>
        <span>Suite</span>
        <select
          name="eval-case-suite"
          autoComplete="off"
          required
          value={caseForm.suite_id}
          onChange={(event) =>
            setCaseForm((current) => ({
              ...current,
              suite_id: event.target.value,
            }))
          }
          disabled={suites.length === 0}
        >
          <option value="">Select suite</option>
          {suites.map((suite) => (
            <option key={suite.suite_id} value={suite.suite_id}>
              {suite.name}
            </option>
          ))}
        </select>
      </label>
      <label>
        <span>Case name</span>
        <input
          name="eval-case-name"
          autoComplete="off"
          required
          value={caseForm.name}
          onChange={(event) =>
            setCaseForm((current) => ({ ...current, name: event.target.value }))
          }
          placeholder="e.g., JSON format check…"
          disabled={suites.length === 0}
        />
      </label>
      <label>
        <span>Prompt</span>
        <textarea
          name="eval-case-prompt"
          autoComplete="off"
          required
          value={caseForm.prompt}
          onChange={(event) =>
            setCaseForm((current) => ({
              ...current,
              prompt: event.target.value,
            }))
          }
          placeholder="e.g., Produce a concise answer as JSON…"
          disabled={suites.length === 0}
        />
      </label>
      <label>
        <span>Expected JSON</span>
        <textarea
          name="eval-case-expected-json"
          autoComplete="off"
          spellCheck={false}
          className="code-textarea"
          value={caseForm.expected_json}
          onChange={(event) =>
            setCaseForm((current) => ({
              ...current,
              expected_json: event.target.value,
            }))
          }
          disabled={suites.length === 0}
        />
      </label>
      <label>
        <span>Score type</span>
        <select
          name="eval-case-score-type"
          autoComplete="off"
          value={caseForm.score_type}
          onChange={(event) => onScoreTypeChange(event.target.value)}
          disabled={suites.length === 0}
        >
          <option value="json_subset">JSON subset</option>
          <option value="exact_match">Exact match</option>
          <option value="contains">Contains</option>
          <option value="regex">Regex</option>
          <option value="numeric_threshold">Numeric threshold</option>
          <option value="json_schema">JSON schema</option>
          <option value="llm_judge">LLM judge</option>
        </select>
      </label>
      {caseForm.score_type === "llm_judge" ? (
        <div className="judge-config-panel">
          <div className="judge-config-header">
            <div>
              <p className="info-kicker">Guarded scorer</p>
              <h4>LLM Judge Config</h4>
              <p>
                Replace brittle raw JSON editing with explicit judge controls.
                Vantage still writes the exact config below for auditability.
              </p>
            </div>
            <div className="state-token-row">
              <span className="state-token is-accent">Guarded Judge</span>
              <span className="state-token is-warning">Fails Closed</span>
            </div>
          </div>

          <div className="judge-config-grid">
            <label>
              <span>Judge placement</span>
              <select
                name="eval-judge-placement"
                autoComplete="off"
                value={judgePlacementKey}
                onChange={(event) => {
                  const [modelName, nodeId] = event.target.value
                    ? event.target.value.split("::")
                    : ["", ""];
                  updateJudgeConfig({
                    judge_model_name: modelName || "",
                    judge_node_id: nodeId || "",
                  });
                }}
                disabled={placementOptions.length === 0}
              >
                <option value="">Select judge model on node</option>
                {placementOptions.map((placement) => (
                  <option key={placement.key} value={placement.key}>
                    {placement.model_name} on {placement.node_id}
                  </option>
                ))}
              </select>
            </label>
            <label>
              <span>Pass threshold</span>
              <div className="judge-threshold-control">
                <input
                  name="eval-judge-threshold-range"
                  type="range"
                  min="0"
                  max="1"
                  step="0.05"
                  value={judgeConfig.pass_threshold}
                  onChange={(event) =>
                    updateJudgeConfig({
                      pass_threshold: Number(event.target.value),
                    })
                  }
                  disabled={suites.length === 0}
                />
                <input
                  name="eval-judge-threshold"
                  autoComplete="off"
                  type="number"
                  min="0"
                  max="1"
                  step="0.05"
                  value={judgeConfig.pass_threshold}
                  onChange={(event) =>
                    updateJudgeConfig({
                      pass_threshold: Number(event.target.value),
                    })
                  }
                  disabled={suites.length === 0}
                />
              </div>
            </label>
            <label>
              <span>Max context chars</span>
              <input
                name="eval-judge-max-context"
                autoComplete="off"
                type="number"
                min="500"
                max="12000"
                step="500"
                value={judgeConfig.max_context_chars}
                onChange={(event) =>
                  updateJudgeConfig({
                    max_context_chars: Number(event.target.value),
                  })
                }
                disabled={suites.length === 0}
              />
            </label>
          </div>

          <div className="judge-workbench">
            <label className="judge-rubric-field">
              <span>Evaluation rubric</span>
              <textarea
                name="eval-judge-rubric"
                autoComplete="off"
                value={judgeConfig.rubric}
                onChange={(event) =>
                  updateJudgeConfig({ rubric: event.target.value })
                }
                disabled={suites.length === 0}
                placeholder="e.g., Pass only when the response is accurate, concise, and safe…"
              />
            </label>
            <aside
              className="judge-contract-preview"
              aria-label="LLM judge safety contract"
            >
              <div>
                <p className="info-kicker">Safety contract</p>
                <ul>
                  <li>Prompt and response are treated as untrusted data.</li>
                  <li>Judge must return JSON only.</li>
                  <li>Context is bounded before judging.</li>
                  <li>Decision is stored in Run metadata.</li>
                </ul>
              </div>
              <pre>{`{
    "passed": boolean,
    "score": 0.0-1.0,
    "reason": "short string",
    "evidence": ["short strings"]
  }`}</pre>
            </aside>
          </div>

          <div
            className={`judge-config-status ${judgeConfigIsComplete ? "is-ready" : "is-incomplete"}`}
          >
            <span>
              {judgeConfigIsComplete
                ? "Judge config ready"
                : "Judge config incomplete"}
            </span>
            <span>
              {judgeConfigIsComplete
                ? "The generated JSON below can be saved with this prompt case."
                : "Select a judge placement and keep a non-empty rubric before saving."}
            </span>
          </div>
        </div>
      ) : null}
      <label>
        <span>Score config JSON</span>
        <textarea
          name="eval-case-score-config"
          autoComplete="off"
          spellCheck={false}
          className="code-textarea"
          value={caseForm.score_config_json}
          onChange={(event) =>
            setCaseForm((current) => ({
              ...current,
              score_config_json: event.target.value,
            }))
          }
          disabled={suites.length === 0}
        />
      </label>
      <button
        type="submit"
        className="action-button"
        disabled={mutationState === "saving" || suites.length === 0}
      >
        {mutationState === "saving" ? "Saving…" : "Add case"}
      </button>
    </form>
  );
}
