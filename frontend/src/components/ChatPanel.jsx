import { useEffect, useRef, useState } from "react";

function Bubble({ role, children }) {
  return <div className={`bubble bubble-${role}`}>{children}</div>;
}

export default function ChatPanel({ messages, onSend, disabled, onDeploy, canDeploy, deploying }) {
  const [input, setInput] = useState("");
  const listRef = useRef(null);

  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: "smooth" });
  }, [messages]);

  const submit = (e) => {
    e.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || disabled) return;
    onSend(trimmed);
    setInput("");
  };

  return (
    <div className="chat-panel">
      <div className="chat-messages" ref={listRef}>
        {messages.map((m, i) => (
          <Bubble key={i} role={m.role}>
            {m.content}
          </Bubble>
        ))}
        {disabled && (
          <div className="bubble bubble-assistant bubble-typing">
            <span className="typing-dot" />
            <span className="typing-dot" />
            <span className="typing-dot" />
          </div>
        )}
      </div>

      {canDeploy && (
        <div className="deploy-bar">
          <button className="btn btn-primary" onClick={onDeploy} disabled={deploying}>
            {deploying ? "Deploying…" : "Deploy Network"}
          </button>
        </div>
      )}

      <form className="chat-input-bar" onSubmit={submit}>
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Describe the network you want to deploy…"
          disabled={disabled}
        />
        <button type="submit" className="btn btn-primary" disabled={disabled || !input.trim()}>
          Send
        </button>
      </form>
    </div>
  );
}
