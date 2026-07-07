import os
import subprocess
import time

from deployer import deploy
from intent_schema import NetworkIntent
from ip_allocator import allocate_ips, allocate_loopbacks
from orchestrator import fix_configs, generate_configs, generate_topology_yaml
from validator import validate

MAX_RETRIES = 3


def run_pipeline(intent: NetworkIntent):
    """Run topology generation, config generation, validation and deployment.

    Yields human-readable progress messages so callers (CLI or web) can
    stream them to the user as the pipeline advances.
    """
    yield from _ensure_batfish_running()

    yield "Generating ContainerLab topology..."
    topology_yaml = generate_topology_yaml(intent)
    yield f"Topology YAML:\n{topology_yaml}"

    yield "Allocating IP addresses..."
    ip_map = allocate_ips(topology_yaml)
    if intent.protocol == "ibgp":
        names = intent.custom_names or [f"R{i+1}" for i in range(intent.router_count)]
        ip_map.update(allocate_loopbacks(names))
    for (node, iface), ip in sorted(ip_map.items()):
        yield f"  {node} {iface}: {ip}"

    yield "Generating device configurations..."
    configs = generate_configs(intent, topology_yaml, ip_map)
    yield f"Generated configs for: {list(configs.keys())}"

    for attempt in range(MAX_RETRIES):
        yield f"Validating configs (attempt {attempt + 1}/{MAX_RETRIES})..."
        errors = validate(topology_yaml, configs, intent.protocol)

        if not errors:
            yield "Validation passed."
            break

        yield "Validation errors:"
        for e in errors:
            yield f"  - {e}"

        if any(e.startswith("Batfish unavailable") for e in errors):
            yield "Cannot deploy without Batfish validation."
            return

        if attempt == MAX_RETRIES - 1:
            yield "Max retries reached. Manual intervention required."
            yield "Final configs written to ./failed_configs/"
            _dump_configs(configs, "./failed_configs")
            return

        yield "Regenerating failed configs..."
        configs = fix_configs(configs, errors, intent, topology_yaml, ip_map)

    yield "Deploying network..."
    deploy(topology_yaml, configs, intent.vendor)
    yield "Deployment complete."


def _ensure_batfish_running():
    """Start the Batfish Docker container if it's not already running."""
    try:
        result = subprocess.run(
            ["docker", "inspect", "-f", "{{.State.Running}}", "batfish"],
            capture_output=True, text=True
        )
        if result.returncode == 0 and result.stdout.strip() == "true":
            yield "Batfish is already running."
            return
    except FileNotFoundError:
        yield "WARNING: Docker not found — skipping Batfish startup."
        return

    yield "Starting Batfish container..."
    subprocess.run(
        ["docker", "run", "-d", "--name", "batfish",
         "-p", "9996:9996", "-p", "9997:9997", "batfish/batfish"],
        capture_output=True
    )
    time.sleep(5)
    yield "Batfish started."


def _dump_configs(configs: dict[str, str], output_dir: str) -> None:
    os.makedirs(output_dir, exist_ok=True)
    for router_name, config_text in configs.items():
        path = os.path.join(output_dir, f"{router_name}.cfg")
        with open(path, "w") as f:
            f.write(config_text)
