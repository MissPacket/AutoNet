import json
import re
import anthropic
from intent_schema import NetworkIntent
from ip_allocator import ip_map_to_str

client = anthropic.Anthropic()

SYSTEM_PROMPT = """You are a network configuration expert.
You generate ContainerLab topology YAML and complete device configurations based on network intents.
Always output valid, production-quality configurations that would work on real devices."""

VENDOR_TOPOLOGY_HINTS = {
    "arista": "Use kind: ceos and image: ceos:4.35.1F.",
    "cisco_iosxe": "Use kind: vr-csr (vrnetlab) for Cisco IOS-XE. Set an appropriate image tag.",
    "cisco_nxos": "Use kind: vr-n9kv (vrnetlab) for Cisco NX-OS. Set an appropriate image tag.",
}

VENDOR_CONFIG_HINTS = {
    "arista": (
        "Arista EOS syntax. Always include 'ip routing' at the global config level (mandatory for cEOS). "
        "For eAPI, include 'management api http-commands' with 'no shutdown' and 'protocol http' "
        "so eAPI listens on HTTP port 80 (not HTTPS). "
        "Include 'no aaa root' and create the admin user with a password using: "
        "'username admin privilege 15 role network-admin secret admin'. "
        "Do NOT use 'nopassword' — eAPI requires password-based authentication."
    ),
    "cisco_iosxe": (
        "Cisco IOS-XE syntax. Use 'ip address' on interfaces, 'router bgp'/'router ospf' for protocols. "
        "Use standard IOS-XE CLI conventions."
    ),
    "cisco_nxos": (
        "Cisco NX-OS syntax. Enable required features first (e.g. 'feature bgp', 'feature ospf'). "
        "Use NX-OS interface and protocol syntax."
    ),
}

PROTOCOL_CONFIG_HINTS = {
    "ospf": (
        "Configure OSPF on all inter-router interfaces. "
        "On every inter-router interface you MUST include two of: "
        "'ip ospf area 0', 'ip ospf network point-to-point'"
        "Also include 'ip routing' at the global config level (required for cEOS). "
        "No BGP configuration needed."
    ),
    "ibgp": (
        "Configure iBGP full mesh. All routers share the same AS. "
        "Loopback0 IPs are provided in the interface IP assignments — assign them exactly. "
        "Peer using loopback0 IPs with 'update-source loopback0' and 'next-hop-self' on all sessions. "
        "Run OSPF area 0 on all physical interfaces as the underlay to make loopbacks reachable. "
        "Advertise loopback0 prefixes into OSPF. Do not use static routes."
    ),
    "ebgp": (
        "Configure eBGP underlay. Each router has a unique ASN. "
        "Peer on directly connected interface IPs (not loopbacks). "
        "Advertise loopback0 prefixes for cross-fabric reachability."
    ),
}


def _default_asns(intent: NetworkIntent, names: list[str]) -> list[int]:
    if intent.protocol == "ospf":
        return []
    if intent.protocol == "ibgp":
        asn = intent.custom_asns[0] if intent.custom_asns else 65000
        return [asn] * len(names)
    # ebgp — unique ASN per device
    return intent.custom_asns or [65000 + i + 1 for i in range(len(names))]


def _extract_json(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-z]*\n?", "", text)
        text = re.sub(r"\n?```$", "", text)
    return json.loads(text)


def generate_topology_yaml(intent: NetworkIntent) -> str:
    names = intent.custom_names or [f"R{i+1}" for i in range(intent.router_count)]
    asns = _default_asns(intent, names)
    asn_line = f"\nasns: {asns}" if asns else ""

    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=2048,
        system=[{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}],
        messages=[{
            "role": "user",
            "content": f"""Generate a ContainerLab topology YAML for this network intent:

topology_type: {intent.topology_type}
router_count: {intent.router_count}
vendor: {intent.vendor}
protocol: {intent.protocol}
router_names: {names}{asn_line}

Rules:
- {VENDOR_TOPOLOGY_HINTS[intent.vendor]}
- Assign eth interfaces sequentially (eth1, eth2, ...) per link
- For ring: close the loop. For mesh: all pairs. For spine_leaf: first half are spines.
- Output ONLY valid YAML, no explanation, no markdown fences."""
        }]
    )
    return response.content[0].text.strip()


def generate_configs(
    intent: NetworkIntent,
    topology_yaml: str,
    ip_map: dict[tuple[str, str], str],
) -> dict[str, str]:
    names = intent.custom_names or [f"R{i+1}" for i in range(intent.router_count)]
    asns = _default_asns(intent, names)
    asn_line = f"\n- asn_map: {dict(zip(names, asns))}" if asns else ""

    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=8192,
        system=[{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}],
        messages=[{
            "role": "user",
            "content": f"""Generate complete device configurations for each router.

Intent:
- topology_type: {intent.topology_type}
- vendor: {intent.vendor}
- protocol: {intent.protocol}
- router_names: {names}{asn_line}

ContainerLab topology YAML:
{topology_yaml}

Interface IP assignments (use EXACTLY these — do not invent or change any IP addresses):
{ip_map_to_str(ip_map)}

Requirements:
- Assign each interface the IP listed above — no deviations
- {PROTOCOL_CONFIG_HINTS[intent.protocol]}
- {VENDOR_CONFIG_HINTS[intent.vendor]}

Output a JSON object mapping router names to their complete CLI configuration text.
Format: {{"R1": "hostname R1\\ninterface ...", "R2": "..."}}
Output ONLY the JSON, no explanation, no markdown."""
        }]
    )
    return _extract_json(response.content[0].text)


def fix_configs(
    configs: dict[str, str],
    errors: list[str],
    intent: NetworkIntent,
    topology_yaml: str,
    ip_map: dict[tuple[str, str], str],
) -> dict[str, str]:
    error_text = "\n".join(f"  - {e}" for e in errors)

    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=8192,
        system=[{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}],
        messages=[{
            "role": "user",
            "content": f"""Fix the device configurations that have validation errors.

Current configs:
{json.dumps(configs, indent=2)}

ContainerLab topology:
{topology_yaml}

Interface IP assignments (authoritative — do not change any IP addresses):
{ip_map_to_str(ip_map)}

Validation errors:
{error_text}

Fix ONLY the routers that appear in the errors. Keep other configs unchanged.
Ensure fixed configs are consistent with the topology and IP assignments above.

Output a JSON object containing ONLY the fixed router configs (same format as input).
Output ONLY the JSON, no explanation, no markdown."""
        }]
    )
    fixed = _extract_json(response.content[0].text)
    configs.update(fixed)
    return configs
