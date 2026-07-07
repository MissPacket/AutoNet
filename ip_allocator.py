import yaml
import ipaddress

_BASE_PREFIX = ipaddress.IPv4Network("10.0.0.0/8")
_LINK_PREFIX_LEN = 30
_LOOPBACK_BASE = ipaddress.IPv4Network("192.168.0.0/24")


def allocate_ips(topology_yaml: str) -> dict[tuple[str, str], str]:
    topo = yaml.safe_load(topology_yaml)
    links = topo.get("topology", {}).get("links", [])

    subnets = _BASE_PREFIX.subnets(new_prefix=_LINK_PREFIX_LEN)
    result: dict[tuple[str, str], str] = {}

    for link in links:
        endpoints = link["endpoints"]
        subnet = next(subnets)
        hosts = list(subnet.hosts())
        for i, endpoint in enumerate(endpoints):
            node, iface = endpoint.split(":")
            result[(node, iface)] = f"{hosts[i]}/{_LINK_PREFIX_LEN}"

    return result


def allocate_loopbacks(names: list[str]) -> dict[tuple[str, str], str]:
    hosts = list(_LOOPBACK_BASE.hosts())
    return {(name, "loopback0"): f"{hosts[i]}/32" for i, name in enumerate(names)}


def ip_map_to_str(ip_map: dict[tuple[str, str], str]) -> str:
    lines = [f"  {node} {iface}: {ip}" for (node, iface), ip in sorted(ip_map.items())]
    return "\n".join(lines)
