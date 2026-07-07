import ipaddress
import json
import secrets
import threading
import uuid

import yaml
from dotenv import load_dotenv
load_dotenv()

from flask import Flask, Response, jsonify, request, send_from_directory, session

from intent_parser import IntentConversation
from pipeline import run_pipeline

app = Flask(__name__, static_folder="static", static_url_path="/static")
app.secret_key = secrets.token_hex(16)

# Ordered list of pipeline milestones we surface to the dashboard.
# Each entry is (match_predicate, stage_key, label).
_MILESTONES = [
    (lambda m: m == "Generating ContainerLab topology...", "topology", "Generating topology YAML"),
    (lambda m: m == "Generating device configurations...", "configs", "Generating configs"),
    (lambda m: m.startswith("Validating configs (attempt"), "validating", "Validating configs"),
    (lambda m: m == "Validation passed.", "validated", "Validation passed"),
    (lambda m: m == "Deploying network...", "deploying", "Deploying network"),
    (lambda m: m == "Deployment complete.", "complete", "Deployment complete"),
]

_ERROR_MESSAGES = {
    "Cannot deploy without Batfish validation.",
    "Max retries reached. Manual intervention required.",
}

_TOPOLOGY_YAML_PREFIX = "Topology YAML:\n"


def _extract_topology_graph(message: str):
    """Parse the pipeline's raw topology YAML dump into a simple node/link graph."""
    if not message.startswith(_TOPOLOGY_YAML_PREFIX):
        return None
    try:
        topo = yaml.safe_load(message[len(_TOPOLOGY_YAML_PREFIX):]) or {}
        nodes = list(topo.get("topology", {}).get("nodes", {}).keys())
        links = []
        for link in topo.get("topology", {}).get("links", []):
            endpoints = link.get("endpoints", [])
            if len(endpoints) == 2:
                a_node, a_iface = endpoints[0].split(":")
                b_node, b_iface = endpoints[1].split(":")
                links.append({"a": a_node, "aIface": a_iface, "b": b_node, "bIface": b_iface})
        return {"nodes": nodes, "links": links}
    except Exception:
        return None


def _parse_ip_line(message: str):
    """Parse an IP-allocation detail line like '  R1 eth1: 10.0.0.1/30' into (node, iface, ip)."""
    if not message.startswith("  ") or message.startswith("  - "):
        return None
    rest = message[2:]
    if ":" not in rest:
        return None
    node_iface, _, ip = rest.rpartition(":")
    parts = node_iface.strip().split(" ")
    if len(parts) != 2:
        return None
    return parts[0], parts[1], ip.strip()


def _last_octet(ip_cidr):
    if not ip_cidr:
        return None
    addr = ip_cidr.split("/")[0]
    parts = addr.split(".")
    return parts[-1] if len(parts) == 4 else None


def _enrich_graph_with_ips(graph: dict, ip_map: dict):
    """Attach per-endpoint IP last-octet and the link subnet to each graph link."""
    links = []
    for link in graph["links"]:
        a_ip = ip_map.get((link["a"], link["aIface"]))
        b_ip = ip_map.get((link["b"], link["bIface"]))
        subnet = None
        if a_ip:
            try:
                subnet = str(ipaddress.ip_interface(a_ip).network)
            except ValueError:
                subnet = None
        links.append({
            **link,
            "aIp": a_ip,
            "bIp": b_ip,
            "aLastOctet": _last_octet(a_ip),
            "bLastOctet": _last_octet(b_ip),
            "subnet": subnet,
        })
    return {"nodes": graph["nodes"], "links": links}


def _map_to_stage_event(message: str):
    """Map a raw pipeline message to a milestone stage event, or None to skip it."""
    for predicate, stage, label in _MILESTONES:
        if predicate(message):
            return {"stage": stage, "label": label, "status": "active"}
    if message in _ERROR_MESSAGES or message.startswith("WARNING"):
        return {"stage": "error", "label": message, "status": "error"}
    return None

# In-memory session store: session_id -> {"conversation": IntentConversation, "intent": NetworkIntent | None}
_SESSIONS: dict[str, dict] = {}
_LOCK = threading.Lock()


def _get_session():
    session_id = session.get("session_id")
    with _LOCK:
        if not session_id or session_id not in _SESSIONS:
            session_id = uuid.uuid4().hex
            session["session_id"] = session_id
            _SESSIONS[session_id] = {"conversation": IntentConversation(), "intent": None}
        return session_id, _SESSIONS[session_id]


@app.route("/")
def index():
    return send_from_directory("static/dist", "index.html")


@app.route("/api/message", methods=["POST"])
def api_message():
    data = request.get_json(force=True, silent=True) or {}
    message = str(data.get("message", "")).strip()
    if not message:
        return jsonify({"type": "error", "error": "Empty message"}), 400

    _, state = _get_session()

    if state["intent"] is not None:
        # Previous deployment already completed — start a fresh conversation
        state["conversation"] = IntentConversation()
        state["intent"] = None

    try:
        kind, payload = state["conversation"].send(message)
    except Exception as e:
        return jsonify({"type": "error", "error": str(e)}), 500

    if kind == "intent":
        state["intent"] = payload
        return jsonify({"type": "intent_ready", "intent": payload.model_dump(mode="json")})

    return jsonify({"type": "clarify", **payload})


@app.route("/api/deploy")
def api_deploy():
    _, state = _get_session()
    intent = state.get("intent")
    if intent is None:
        return jsonify({"type": "error", "error": "No intent ready to deploy"}), 400

    def stream():
        pending_graph = None
        ip_map = {}
        try:
            for message in run_pipeline(intent):
                graph = _extract_topology_graph(message)
                if graph is not None:
                    pending_graph = graph
                    continue

                ip_line = _parse_ip_line(message)
                if ip_line is not None:
                    node, iface, ip = ip_line
                    ip_map[(node, iface)] = ip
                    continue

                event = _map_to_stage_event(message)
                if event is not None:
                    if event["stage"] == "configs" and pending_graph is not None:
                        enriched = _enrich_graph_with_ips(pending_graph, ip_map)
                        topo_event = {
                            "stage": "topology",
                            "label": "Generating topology YAML",
                            "status": "complete",
                            "graph": enriched,
                        }
                        yield f"data: {json.dumps(topo_event)}\n\n"
                        pending_graph = None
                    yield f"data: {json.dumps(event)}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'stage': 'error', 'label': str(e), 'status': 'error'})}\n\n"
        finally:
            state["intent"] = None
            yield "event: done\ndata: {}\n\n"

    return Response(stream(), mimetype="text/event-stream")


if __name__ == "__main__":
    app.run(debug=True, port=5000, threaded=True)
