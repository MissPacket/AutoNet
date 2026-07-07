import os
import tempfile
import yaml

try:
    from pybatfish.client.session import Session
    BATFISH_AVAILABLE = True
except ImportError:
    BATFISH_AVAILABLE = False


def validate(topology_yaml: str, configs: dict[str, str], protocol: str) -> list[str]:
    if not BATFISH_AVAILABLE:
        return ["Batfish unavailable: install pybatfish and ensure Batfish service is running before deploying"]

    with tempfile.TemporaryDirectory() as tmpdir:
        configs_dir = os.path.join(tmpdir, "configs")
        os.makedirs(configs_dir)

        for router_name, config_text in configs.items():
            with open(os.path.join(configs_dir, router_name), "w") as f:
                f.write(config_text)

        bf = Session(host="localhost")
        bf.set_network("intent-net")
        bf.init_snapshot(tmpdir, name="snapshot", overwrite=True)

        errors = []

        try:
            issues = bf.q.initIssues().answer().frame()
            for _, row in issues.iterrows():
                node = row.get("Nodes", "unknown")
                issue = row.get("Issue", str(row))
                errors.append(f"{node}: {issue}")
        except Exception as e:
            errors.append(f"Batfish initIssues failed: {e}")
            return errors

        if protocol == "ospf":
            try:
                ospf = bf.q.ospfSessionCompatibility().answer().frame()
                for _, row in ospf.iterrows():
                    status = row.get("Session_Status", "")
                    if status != "ESTABLISHED":
                        iface = row.get("Interface", "unknown")
                        remote = row.get("Remote_Interface", "unknown")
                        errors.append(
                            f"OSPF adjacency not established on {iface} "
                            f"with {remote}: status={status}"
                        )
            except Exception:
                pass

        if protocol in ("ibgp", "ebgp"):
            try:
                bgp = bf.q.bgpSessionStatus().answer().frame()
                for _, row in bgp.iterrows():
                    status = row.get("Established_Status", "")
                    if status != "ESTABLISHED":
                        node = row.get("Node", "unknown")
                        remote_ip = row.get("Remote_IP", "unknown")
                        errors.append(
                            f"BGP session not established on {node}: "
                            f"neighbor {remote_ip} status={status}"
                        )
            except Exception:
                pass

        return errors
