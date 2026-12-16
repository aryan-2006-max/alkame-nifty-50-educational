import { useEffect, useState } from "react";
import { fetchHistory, fetchOverrides, fetchSignal, submitOverride } from "../api";

const OVERRIDE_ACTIONS = ["BUY", "SELL", "HOLD"];

function ConfidenceDisplay({ calibratedConfidence, rawConfidence, agreementFraction }) {
  // Never show an uncalibrated raw score as a probability percentage.
  const rawScoreText =
    typeof rawConfidence === "number" ? rawConfidence.toFixed(2) : "N/A";
  const agreementText =
    typeof agreementFraction === "number" ? `${(agreementFraction * 100).toFixed(0)}%` : "N/A";

  if (calibratedConfidence === null || calibratedConfidence === undefined) {
    return (
      <div className="confidence-warning">
        <p>
          ⚠️ Calibrated probability: unavailable — not enough resolved history for this symbol yet.
          Treat this signal as directional only, not a trustworthy win probability.
        </p>
        <p className="score-meta">
          Raw model score (uncalibrated, not a probability): {rawScoreText} / 1.00 · Model agreement: {agreementText}
        </p>
      </div>
    );
  }
  return (
    <div className="confidence-value">
      <p>Calibrated probability: {(calibratedConfidence * 100).toFixed(1)}%</p>
      <p className="score-meta">
        Raw model score (uncalibrated): {rawScoreText} / 1.00 · Model agreement: {agreementText}
      </p>
    </div>
  );
}

function actionColor(action) {
  if (action === "BUY") return "#1a7f37";
  if (action === "SELL") return "#cf222e";
  return "#57606a"; // HOLD
}

export default function SignalCard({ symbol }) {
  const [signal, setSignal] = useState(null);
  const [overrides, setOverrides] = useState([]);
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  // Human override form state
  const [overrideAction, setOverrideAction] = useState("HOLD");
  const [overrideReason, setOverrideReason] = useState("");
  const [overrideActor, setOverrideActor] = useState("default_trader");
  const [overrideError, setOverrideError] = useState(null);
  const [overrideSuccess, setOverrideSuccess] = useState(null);
  const [submittingOverride, setSubmittingOverride] = useState(false);

  useEffect(() => {
    let cancelled = false;

    const loadSignalData = async () => {
      setLoading(true);
      setError(null);
      setOverrideError(null);
      setOverrideSuccess(null);

      try {
        const [signalRes, overridesRes, historyRes] = await Promise.allSettled([
          fetchSignal(symbol),
          fetchOverrides(symbol, 5),
          fetchHistory(symbol, 5),
        ]);

        if (cancelled) return;

        if (signalRes.status === "rejected") {
          setSignal(null);
          setError(signalRes.reason?.message || String(signalRes.reason));
          return;
        }

        const data = signalRes.value;
        setSignal(data);
        setOverrideAction(data.action || "HOLD");

        if (overridesRes.status === "fulfilled" && Array.isArray(overridesRes.value?.overrides)) {
          setOverrides(overridesRes.value.overrides);
        } else {
          setOverrides([]);
        }

        if (historyRes.status === "fulfilled" && Array.isArray(historyRes.value?.predictions)) {
          setHistory(historyRes.value.predictions);
        } else {
          setHistory([]);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err.message || String(err));
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    };

    loadSignalData();

    return () => {
      cancelled = true; // avoids setting state on an unmounted component or stale request
    };
  }, [symbol]);

  const handleOverrideSubmit = async (e) => {
    e.preventDefault();
    if (!signal) return;

    const cleanReason = overrideReason.trim();
    if (!cleanReason) {
      setOverrideError("A reason is mandatory to record an override.");
      setOverrideSuccess(null);
      return;
    }

    setSubmittingOverride(true);
    setOverrideError(null);
    setOverrideSuccess(null);

    try {
      const currentEffectiveAction = signal.action;
      const recorded = await submitOverride({
        symbol: signal.symbol,
        original_action: currentEffectiveAction,
        overridden_action: overrideAction,
        reason: cleanReason,
        created_by: overrideActor.trim() || "default_trader",
      });

      setOverrides((prev) => [recorded, ...prev].slice(0, 5));
      setSignal((prev) =>
        prev
          ? {
              ...prev,
              action: recorded.overridden_action,
              reasoning: [
                ...(prev.reasoning || []),
                `HUMAN OVERRIDE #${recorded.id} by ${recorded.created_by}: changed action from ${recorded.original_action} to ${recorded.overridden_action}. Reason: ${recorded.reason}`,
              ],
            }
          : prev
      );
      setOverrideReason("");
      setOverrideSuccess(
        `Override #${recorded.id} saved (${recorded.original_action} -> ${recorded.overridden_action}).`
      );
    } catch (err) {
      setOverrideError(err.message || String(err));
    } finally {
      setSubmittingOverride(false);
    }
  };

  if (loading) return <div className="signal-card">Loading signal for {symbol}...</div>;
  if (error) return <div className="signal-card signal-card-error">Error: {error}</div>;
  if (!signal) return null;

  return (
    <div className="signal-card">
      <div className="signal-card-header">
        <div>
          <h2>{signal.symbol}</h2>
          <p className="signal-meta">
            Horizon: {signal.horizon || "INTRADAY"} · Directional Bias: {signal.directional_bias || signal.model_predicted_class}
          </p>
        </div>
        <span className="action-badge" style={{ backgroundColor: actionColor(signal.action) }}>
          {signal.action}
        </span>
      </div>

      {signal.position_intent_summary && (
        <p className="intent-notice">
          <strong>Position Intent ({signal.position_intent}):</strong> {signal.position_intent_summary}
        </p>
      )}

      {signal.suppressed && (
        <p className="suppressed-notice">
          This signal was suppressed to HOLD. Reasons: {signal.suppression_reasons.join(" ")}
        </p>
      )}

      <ConfidenceDisplay
        calibratedConfidence={signal.calibrated_confidence}
        rawConfidence={signal.raw_confidence}
        agreementFraction={signal.agreement_fraction}
      />

      {(signal.target_price !== null && signal.target_price !== undefined) ||
      (signal.stop_loss !== null && signal.stop_loss !== undefined) ? (
        <div className="levels-row">
          <span>
            Stop Threshold: {signal.stop_loss != null ? `₹${Number(signal.stop_loss).toFixed(2)}` : "N/A"}
          </span>
          <span>
            Reference Target: {signal.target_price != null ? `₹${Number(signal.target_price).toFixed(2)}` : "N/A"}
          </span>
        </div>
      ) : null}

      <h3>Downside (read this first)</h3>
      <p>{signal.downside_summary}</p>

      <h3>Upside</h3>
      <p>{signal.upside_summary}</p>

      <h3>Reasoning</h3>
      <ul>
        {signal.reasoning.map((line, i) => (
          <li key={i}>{line}</li>
        ))}
      </ul>

      {signal.contributing_events.length > 0 && (
        <>
          <h3>Contributing events</h3>
          <ul>
            {signal.contributing_events.map((e, i) => (
              <li key={e.event_id || `${e.scope}-${i}`}>
                [{e.scope}] {e.headline_or_label}
              </li>
            ))}
          </ul>
        </>
      )}

      <p className="global-risk-line">
        Global risk level: {signal.global_risk_level}
        {signal.risk_toggle_enabled ? " (risk toggle ENABLED)" : " (risk toggle off)"}
      </p>

      <section className="override-section">
        <h3>Human Decision &amp; Override Audit</h3>
        <form onSubmit={handleOverrideSubmit} className="override-form">
          <label>
            Action:
            <select
              value={overrideAction}
              onChange={(e) => setOverrideAction(e.target.value)}
            >
              {OVERRIDE_ACTIONS.map((act) => (
                <option key={act} value={act}>
                  {act}
                </option>
              ))}
            </select>
          </label>

          <label>
            Trader ID:
            <input
              type="text"
              value={overrideActor}
              onChange={(e) => setOverrideActor(e.target.value)}
              placeholder="default_trader"
            />
          </label>

          <label className="override-reason-label">
            Mandatory reason:
            <input
              type="text"
              value={overrideReason}
              onChange={(e) => setOverrideReason(e.target.value)}
              placeholder="Explain why you are overriding or confirming..."
            />
          </label>

          <button type="submit" disabled={submittingOverride}>
            {submittingOverride ? "Recording..." : "Record Override"}
          </button>
        </form>

        {overrideError && <p className="override-error">{overrideError}</p>}
        {overrideSuccess && <p className="override-success">{overrideSuccess}</p>}

        {overrides.length > 0 && (
          <div className="audit-list">
            <h4>Recent Overrides</h4>
            <ul>
              {overrides.map((ov) => (
                <li key={ov.id}>
                  #{ov.id}: {ov.original_action} → {ov.overridden_action} by {ov.created_by} — {ov.reason}
                </li>
              ))}
            </ul>
          </div>
        )}
      </section>

      {history.length > 0 && (
        <section className="history-section">
          <h3>Recent Prediction History</h3>
          <ul>
            {history.map((item) => (
              <li key={item.id}>
                {item.timestamp?.slice(0, 16)} · Action: {item.action} (Lean: {item.model_predicted_class}) ·{" "}
                {item.outcome_resolved
                  ? `Outcome: ${item.outcome_actual_class} (${item.outcome_correct ? "Correct" : "Incorrect"})`
                  : "Outcome: Pending"}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}