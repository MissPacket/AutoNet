import TopologyGraph from "./TopologyGraph.jsx";

const STAGE_ORDER = ["topology", "configs", "validating", "validated", "deploying", "complete"];

const DEFAULT_LABELS = {
  topology: "Generating topology YAML",
  configs: "Generating configs",
  validating: "Validating configs",
  validated: "Validation passed",
  deploying: "Deploying network",
  complete: "Deployment complete",
};

function StageIcon({ status }) {
  if (status === "done") {
    return (
      <svg viewBox="0 0 20 20" fill="none" className="stage-icon">
        <circle cx="10" cy="10" r="10" fill="currentColor" />
        <path d="M6 10.5l2.5 2.5L14 7.5" stroke="#0b0f17" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    );
  }
  if (status === "active") {
    return (
      <svg viewBox="0 0 20 20" fill="none" className="stage-icon spin">
        <circle cx="10" cy="10" r="8.5" stroke="currentColor" strokeWidth="2" opacity="0.25" />
        <path d="M18.5 10a8.5 8.5 0 00-8.5-8.5" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
      </svg>
    );
  }
  if (status === "error") {
    return (
      <svg viewBox="0 0 20 20" fill="none" className="stage-icon">
        <circle cx="10" cy="10" r="10" fill="currentColor" />
        <path d="M10 6v5" stroke="#0b0f17" strokeWidth="1.8" strokeLinecap="round" />
        <circle cx="10" cy="14" r="1" fill="#0b0f17" />
      </svg>
    );
  }
  return <span className="stage-icon dot" />;
}

export default function DeploymentStages({ stages, errorMessage, graph }) {
  const hasStarted = STAGE_ORDER.some((key) => stages[key] && stages[key] !== "pending");

  if (!hasStarted && !errorMessage) {
    return (
      <div className="stages-panel stages-empty">
        <p>Deployment updates will appear here once you confirm an intent.</p>
      </div>
    );
  }

  return (
    <div className="stages-panel">
      <h2 className="stages-title">Deployment Progress</h2>
      <ol className="stage-list">
        {STAGE_ORDER.map((key) => {
          const status = stages[key] || "pending";
          return (
            <li key={key} className={`stage-item stage-${status}`}>
              <StageIcon status={status} />
              <span className="stage-label">{DEFAULT_LABELS[key]}</span>
            </li>
          );
        })}
      </ol>
      {errorMessage && <div className="stage-error">{errorMessage}</div>}
      <TopologyGraph graph={graph} />
    </div>
  );
}

export { STAGE_ORDER };
