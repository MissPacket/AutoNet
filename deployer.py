import os
import re
import shutil
import subprocess
import tempfile
import time

try:
    from napalm import get_network_driver
    NAPALM_AVAILABLE = True
except ImportError:
    NAPALM_AVAILABLE = False


def deploy(topology_yaml: str, configs: dict[str, str], vendor: str) -> None:
    import yaml
    topo = yaml.safe_load(topology_yaml)
    topology_name = topo.get("name", "autonet")
    _destroy_containerlab_topology(topology_name)
    _containerlab_deploy(topology_yaml, configs)
    if vendor == "arista":
        print("Skipping post-deploy eAPI push for Arista: startup-config was applied by ContainerLab.")
        return
    mgmt_ips = _get_mgmt_ips(topology_name)
    for router_name, config_text in configs.items():
        ip = mgmt_ips.get(router_name, "")
        if not ip:
            print(f"WARNING: could not resolve management IP for {router_name}, skipping config push")
            continue
        _push_config(router_name, config_text, mgmt_ip=ip)


def _destroy_containerlab_topology(topology_name: str) -> None:
    result = subprocess.run(
        ["containerlab", "destroy", "--name", topology_name, "--cleanup"],
        capture_output=True,
        text=True,
    )
    if result.returncode == 0:
        if result.stdout.strip():
            print(result.stdout)
        return

    stderr = result.stderr.lower()
    if "not found" in stderr or "no such" in stderr:
        return

    raise RuntimeError(f"ContainerLab destroy failed:\n{result.stderr}")


def _containerlab_deploy(topology_yaml: str, configs: dict[str, str]) -> None:
    configs_dir = tempfile.mkdtemp(prefix="clab-configs-")
    try:
        # Write config files to temp directory
        for router_name, config_text in configs.items():
            config_path = os.path.join(configs_dir, f"{router_name}.cfg")
            with open(config_path, "w") as f:
                f.write(config_text)

        # Patch startup-config paths in topology YAML to point to our temp dir
        def replace_config_path(match):
            filename = os.path.basename(match.group(1))
            return f"startup-config: {os.path.join(configs_dir, filename)}"

        patched_yaml = re.sub(r"startup-config:\s*(\S+)", replace_config_path, topology_yaml)

        with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
            f.write(patched_yaml)
            topology_file = f.name

        try:
            result = subprocess.run(
                ["containerlab", "deploy", "-t", topology_file],
                capture_output=True,
                text=True,
                check=True,
            )
            print(result.stdout)
        except subprocess.CalledProcessError as e:
            raise RuntimeError(f"ContainerLab deploy failed:\n{e.stderr}") from e
        except FileNotFoundError:
            raise RuntimeError("containerlab binary not found — is ContainerLab installed?")
        finally:
            os.unlink(topology_file)
    finally:
        shutil.rmtree(configs_dir, ignore_errors=True)


def _get_mgmt_ips(topology_name: str) -> dict[str, str]:
    """Get management IPs of running containerlab nodes via 'containerlab inspect'."""
    result = subprocess.run(
        ["containerlab", "inspect", "--all", "--format", "json"],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        return {}
    import json
    data = json.loads(result.stdout)
    mgmt_ips = {}
    # JSON structure is {lab_name: [container, ...], ...}
    for containers in data.values():
        if not isinstance(containers, list):
            continue
        for container in containers:
            name = container.get("name", "")
            ip = container.get("ipv4_address", "").split("/")[0]
            # Only include nodes from the current topology
            node_name = name.removeprefix(f"clab-{topology_name}-")
            if node_name != name:  # prefix was matched
                mgmt_ips[node_name] = ip
    return mgmt_ips


def _push_config(router_name: str, config_text: str, mgmt_ip: str = "") -> None:
    if not NAPALM_AVAILABLE:
        print(f"WARNING: napalm not installed — skipping config push for {router_name}")
        return

    hostname = mgmt_ip if mgmt_ip else router_name
    driver = get_network_driver("eos")
    optional_args = {"transport": "http", "port": 80}

    device = driver(
        hostname=hostname,
        username="admin",
        password="admin",
        optional_args=optional_args,
    )

    try:
        # Retry up to 120s — cEOS takes time to boot and start eAPI
        for attempt in range(12):
            try:
                device.open()
                break
            except Exception:
                if attempt == 11:
                    raise
                print(f"  Waiting for eAPI on {router_name} (attempt {attempt + 1}/12)...")
                time.sleep(10)
        device.load_replace_candidate(config=config_text)
        diff = device.compare_config()

        if diff:
            print(f"\n{router_name} config diff:\n{diff}")
            device.commit_config()
            print(f"{router_name}: config committed")
        else:
            print(f"{router_name}: no changes needed")
            device.discard_changes()
    except Exception as e:
        try:
            device.discard_changes()
        except Exception:
            pass
        print(f"WARNING: Could not push config to {router_name} via eAPI: {e}. "
              f"Startup-config was already applied by ContainerLab.")
    finally:
        device.close()
