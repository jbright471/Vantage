// The per-run score detail overlay, opened from the score history table.

import type { EvalScoreRunRecord } from "../../api/client";
import { OverlayHeader, OverlaySurface } from "../../components/OverlaySurface";
import { formatTimestamp } from "./evalsHelpers";

export function ScoreDetailDrawer({ run, onClose }: { run: EvalScoreRunRecord; onClose: () => void }) {
  return (
    <OverlaySurface isOpen onClose={onClose} labelledBy="score-detail-title">
      <OverlayHeader
        titleId="score-detail-title"
        title="Score detail"
        kicker="Eval score"
        meta={run.run_id}
        closeLabel="Close score detail"
        onClose={onClose}
        headingLevel={3}
      />
      <div className="drawer-content">
          <dl className="run-stats-grid">
            <div>
              <dt>Case</dt>
              <dd>{run.case_name}</dd>
            </div>
            <div>
              <dt>Suite</dt>
              <dd>{run.suite_name}</dd>
            </div>
            <div>
              <dt>Target</dt>
              <dd>
                {run.model_name} / {run.node_id}
              </dd>
            </div>
            <div>
              <dt>Result</dt>
              <dd>{run.passed ? "passed" : "failed"}</dd>
            </div>
            <div>
              <dt>Reason</dt>
              <dd>{run.reason ?? "No reason recorded"}</dd>
            </div>
            <div>
              <dt>Duration</dt>
              <dd>{run.duration_ms === null ? "Unknown" : `${run.duration_ms}ms`}</dd>
            </div>
          </dl>

          {run.missing_or_mismatched && run.missing_or_mismatched.length > 0 ? (
            <section className="drawer-section">
              <h4>Missing or mismatched</h4>
              <p>{run.missing_or_mismatched.join(", ")}</p>
            </section>
          ) : null}

          <section className="drawer-section">
            <h4>Response Preview</h4>
            <p>{run.response_preview || "No response preview recorded."}</p>
          </section>

          <section className="json-panel">
            <div className="json-panel-header">
              <h4>Parsed Response JSON</h4>
            </div>
            <pre>
              <code>{JSON.stringify(run.response_json ?? {}, null, 2)}</code>
            </pre>
          </section>
      </div>
    </OverlaySurface>
  );
}
