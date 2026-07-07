import anthropic
from intent_schema import NetworkIntent

client = anthropic.Anthropic()

TOOLS = [
    {
        "name": "submit_intent",
        "description": "Submit a complete network intent when all required fields are known.",
        "input_schema": {
            "type": "object",
            "properties": {
                "topology_type": {
                    "type": "string",
                    "enum": ["ring", "mesh", "spine_leaf"],
                    "description": "Physical topology shape"
                },
                "router_count": {
                    "type": "integer",
                    "description": "Number of routers (minimum 2)"
                },
                "vendor": {
                    "type": "string",
                    "enum": ["arista", "cisco_iosxe", "cisco_nxos"],
                    "description": "Network vendor platform"
                },
                "protocol": {
                    "type": "string",
                    "enum": ["ospf", "ibgp", "ebgp"],
                    "description": "Routing protocol"
                },
                "custom_names": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional custom router names (must match router_count)"
                },
                "custom_asns": {
                    "type": "array",
                    "items": {"type": "integer"},
                    "description": "Optional custom BGP ASNs per router (for BGP topologies)"
                }
            },
            "required": ["topology_type", "router_count", "vendor", "protocol"]
        }
    },
    {
        "name": "ask_clarification",
        "description": "Ask the user for clarification when required fields are missing or ambiguous.",
        "input_schema": {
            "type": "object",
            "properties": {
                "questions": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of specific questions to ask the user"
                },
                "understood_so_far": {
                    "type": "object",
                    "description": "Fields already extracted from the user's input"
                }
            },
            "required": ["questions", "understood_so_far"]
        }
    }
]

SYSTEM_PROMPT = """You are a network intent parser. Extract structured network topology intent from natural language.

You MUST always call one of the two tools — never reply in prose.
- Call `submit_intent` when you have ALL required fields: topology_type, router_count, vendor, protocol.
- Call `ask_clarification` when ANY required field is missing or ambiguous.

Required fields:
- topology_type: ring | mesh | spine_leaf
- router_count: integer >= 2
- vendor: arista | cisco_iosxe | cisco_nxos
- protocol: ospf | ibgp | ebgp

NEVER guess or default missing fields. If vendor is not stated, ask. If protocol is not stated, ask. If topology is ambiguous, ask.
Ask all missing questions in a single `ask_clarification` call — do not ask one at a time."""


def parse_intent(user_input: str) -> NetworkIntent:
    messages = [{"role": "user", "content": user_input}]

    while True:
        response = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=1024,
            system=[{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}],
            tools=TOOLS,
            messages=messages,
        )

        tool_use = next((b for b in response.content if b.type == "tool_use"), None)
        if not tool_use:
            raise ValueError("Model did not call a tool — check system prompt")

        messages.append({"role": "assistant", "content": response.content})

        if tool_use.name == "submit_intent":
            return NetworkIntent(**tool_use.input)

        # ask_clarification
        questions = tool_use.input["questions"]
        understood = tool_use.input["understood_so_far"]

        print("\nI need a few more details:")
        for q in questions:
            print(f"  - {q}")
        if understood:
            print(f"  (Understood so far: {understood})")

        user_answer = input("\nYour answer: ").strip()

        messages.append({
            "role": "user",
            "content": [
                {
                    "type": "tool_result",
                    "tool_use_id": tool_use.id,
                    "content": user_answer,
                }
            ],
        })


class IntentConversation:
    """Turn-based version of parse_intent for callers (e.g. a web UI) that
    can't block on input() and need to resume the conversation across
    separate requests."""

    def __init__(self):
        self.messages: list = []
        self._pending_tool_use_id: str | None = None

    def send(self, user_input: str):
        """Advance the conversation with a new user message.

        Returns ("intent", NetworkIntent) once all required fields are known,
        or ("clarify", {"questions": [...], "understood_so_far": {...}}) when
        more information is needed.
        """
        if self._pending_tool_use_id:
            self.messages.append({
                "role": "user",
                "content": [
                    {
                        "type": "tool_result",
                        "tool_use_id": self._pending_tool_use_id,
                        "content": user_input,
                    }
                ],
            })
            self._pending_tool_use_id = None
        else:
            self.messages.append({"role": "user", "content": user_input})

        response = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=1024,
            system=[{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}],
            tools=TOOLS,
            messages=self.messages,
        )

        tool_use = next((b for b in response.content if b.type == "tool_use"), None)
        if not tool_use:
            raise ValueError("Model did not call a tool — check system prompt")

        self.messages.append({"role": "assistant", "content": response.content})

        if tool_use.name == "submit_intent":
            return "intent", NetworkIntent(**tool_use.input)

        self._pending_tool_use_id = tool_use.id
        return "clarify", {
            "questions": tool_use.input["questions"],
            "understood_so_far": tool_use.input.get("understood_so_far"),
        }
