import { useState, useCallback, useRef } from "react";
import ChatPanel from "./components/ChatPanel.jsx";
import DeploymentStages, { STAGE_ORDER } from "./components/DeploymentStages.jsx";
import { sendMessage, streamDeployment } from "./api.js";
import "./App.css";

const emptyStages = () => Object.fromEntries(STAGE_ORDER.map((k) => [k, "pending"]));

export default function App() {
  const [messages, setMessages] = useState([
    {
      role: "assistant",
      content: "Describe the network you'd like to deploy (topology, vendor, protocol, router count, etc.).",
    },
  ]);
  const [sending, setSending] = useState(false);
  const [canDeploy, setCanDeploy] = useState(false);
  const [deploying, setDeploying] = useState(false);
  const [stages, setStages] = useState(emptyStages());
  const [stageError, setStageError] = useState(null);
  const [topologyGraph, setTopologyGraph] = useState(null);
  const closeStreamRef = useRef(null);

  const addMessage = (role, content) => setMessages((prev) => [...prev, { role, content }]);

  const handleSend = useCallback(async (text) => {
    addMessage("user", text);
    setSending(true);
    try {
      const data = await sendMessage(text);
      if (data.type === "clarify") {
        const questions = data.questions?.join(" ") || "Could you clarify a few more details?";
        addMessage("assistant", questions);
        setCanDeploy(false);
      } else if (data.type === "intent_ready") {
        addMessage(
          "assistant",
          "Got it — intent confirmed. Review the summary and click Deploy Network when ready."
        );
        setCanDeploy(true);
        setStages(emptyStages());
        setStageError(null);
        setTopologyGraph(null);
      }
    } catch (err) {
      addMessage("assistant", `Error: ${err.message}`);
    } finally {
      setSending(false);
    }
  }, []);

  const handleDeploy = useCallback(() => {
    setDeploying(true);
    setStageError(null);
    setStages(emptyStages());
    setTopologyGraph(null);

    const order = STAGE_ORDER;
    closeStreamRef.current?.();
    closeStreamRef.current = streamDeployment({
      onStage: (event) => {
        if (event.stage === "error") {
          setStageError(event.label);
          return;
        }
        if (event.graph) {
          setTopologyGraph(event.graph);
        }
        const idx = order.indexOf(event.stage);
        if (idx === -1) return;
        setStages((prev) => {
          const next = { ...prev };
          order.forEach((key, i) => {
            if (i < idx) next[key] = "done";
          });
          next[event.stage] = event.stage === "complete" ? "done" : "active";
          if (event.stage === "validated") next["validating"] = "done";
          return next;
        });
      },
      onDone: () => {
        setDeploying(false);
        setCanDeploy(false);
        addMessage("assistant", "Deployment finished. Describe another network to start a new deployment.");
      },
      onError: () => {
        setDeploying(false);
        setStageError((prev) => prev || "Connection to server lost.");
      },
    });
  }, []);

  return (
    <div className="app-shell">
      <header className="app-header">
        <div className="brand">
          <span className="brand-mark">
            <svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
              <circle cx="5" cy="5" r="2.6" fill="currentColor" />
              <circle cx="19" cy="5" r="2.6" fill="currentColor" />
              <circle cx="12" cy="12" r="2.6" fill="currentColor" />
              <circle cx="5" cy="19" r="2.6" fill="currentColor" />
              <circle cx="19" cy="19" r="2.6" fill="currentColor" />
              <path
                d="M6.8 6.8L10.2 10.2M13.8 13.8L17.2 17.2M17.2 6.8L13.8 10.2M10.2 13.8L6.8 17.2"
                stroke="currentColor"
                strokeWidth="1.4"
                strokeLinecap="round"
              />
            </svg>
          </span>
          <span className="brand-name">Autonet</span>
        </div>
        <span className="brand-tagline">Intent-Based Network Automation Platform</span>
      </header>

      <main className="app-main">
        <ChatPanel
          messages={messages}
          onSend={handleSend}
          disabled={sending || deploying}
          onDeploy={handleDeploy}
          canDeploy={canDeploy}
          deploying={deploying}
        />
        <DeploymentStages stages={stages} errorMessage={stageError} graph={topologyGraph} />
      </main>
    </div>
  );
}

