# Autonet

Autonet is an intent-based network automation platform. Describe the network you want
in plain English (e.g. *"give me a 4-router OSPF ring using Arista"*) and Autonet will:

1. Parse your request into a structured network intent (via Claude/Anthropic).
2. Generate a ContainerLab topology and per-vendor device configurations.
3. Allocate point-to-point and loopback IP addressing automatically.
4. Validate the configs with [Batfish](https://www.batfish.org/) before touching real infrastructure.
5. Deploy the topology with ContainerLab and push configs via NAPALM/eAPI.

It ships with both a CLI and a web dashboard (Flask + React) that streams live
deployment progress, including a generated network topology diagram.

## Features

- **Conversational intent parsing** — clarifying questions are asked automatically when
  required fields (topology type, router count, vendor, protocol, etc.) are missing or
  ambiguous.
- **Multi-vendor support** — Arista EOS (cEOS), Cisco IOS-XE, and Cisco NX-OS.
- **Topology types** — ring, mesh, and spine-leaf.
- **Routing protocols** — OSPF, iBGP, eBGP.
- **Automatic IP allocation** — point-to-point /30 links from `10.0.0.0/8` and
  `/32` loopbacks from `192.168.0.0/24`.
- **Pre-deploy validation** — configs are checked with Batfish; failed validations are
  automatically regenerated and retried (up to 3 attempts) before falling back to a
  manual-review dump in `./failed_configs/`.
- **Automated deployment** — spins up the topology in ContainerLab and pushes
  configuration to devices over eAPI/NAPALM/Netmiko.
- **Web dashboard** — a React single-page app served by Flask that provides:
  - a chat-style interface for describing intents and answering clarifying questions
  - a live deployment progress tracker (SSE-based) with per-stage status
  - an auto-generated network topology graph annotated with interface names,
    per-link subnets, and allocated IP addresses

## Project Structure

```
main.py              CLI entry point (conversational prompt in the terminal)
web_app.py           Flask app serving the React dashboard + streaming deploy API
intent_parser.py      Claude-driven conversational intent extraction
intent_schema.py      Pydantic schema for a validated NetworkIntent
orchestrator.py       Generates ContainerLab topology YAML + device configs via Claude
ip_allocator.py        Deterministic IP/loopback address allocation
validator.py           Batfish-based pre-deployment config validation
live_validator.py       Post-deployment validation against live devices
deployer.py            ContainerLab + NAPALM/Netmiko deployment logic
pipeline.py             Orchestrates the full generate -> validate -> deploy flow
frontend/               Vite + React source for the web dashboard
static/dist/             Built frontend assets served by Flask (generated, not committed)
```

## Prerequisites

- Python 3.10+
- Node.js + npm (only needed to build/modify the frontend)
- Docker (for the Batfish validation container and ContainerLab)
- An Anthropic API key

## Setup

1. Install Python dependencies:

   ```bash
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```

2. Create a `.env` file in the project root with your Anthropic API key:

   ```
   ANTHROPIC_API_KEY=your-key-here
   ```

3. (Optional, only needed if you change the frontend) Install and build the dashboard:

   ```bash
   cd frontend
   npm install
   npm run build
   ```

   This outputs the production build to `../static/dist`, which Flask serves directly.

## Usage

### CLI

```bash
python3 main.py
```

Describe the network you want at the prompt; the pipeline's progress is printed live
to the terminal.

### Web dashboard

```bash
python3 web_app.py
```

Then open `http://127.0.0.1:5000` in a browser. Chat with the assistant to define your
network intent, then click **Deploy Network** to stream live progress — including the
generated topology graph — as the pipeline runs.

## Notes

- Batfish must be running (or reachable via Docker) for validation to succeed; if it
  isn't available, the pipeline reports the deployment as blocked rather than skipping
  validation.
- `static/dist/` is a build artifact and is intentionally excluded from version control
  — rebuild it with `npm run build` after pulling frontend changes.
