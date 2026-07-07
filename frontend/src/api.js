const API_BASE = "/api";

export async function sendMessage(message) {
  const res = await fetch(`${API_BASE}/message`, {
    method: "POST",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.error || `Request failed (${res.status})`);
  }
  return data;
}

/**
 * Opens an SSE connection to /api/deploy and invokes callbacks as
 * milestone stage events arrive. Returns a function to close the stream.
 */
export function streamDeployment({ onStage, onDone, onError }) {
  const source = new EventSource(`${API_BASE}/deploy`, { withCredentials: true });

  source.onmessage = (event) => {
    try {
      const data = JSON.parse(event.data);
      onStage?.(data);
    } catch {
      // ignore malformed event
    }
  };

  source.addEventListener("done", () => {
    onDone?.();
    source.close();
  });

  source.onerror = () => {
    onError?.();
    source.close();
  };

  return () => source.close();
}
