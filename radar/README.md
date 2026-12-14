# mino-radar

Zero-dependency (Python 3.11+ standard library only) local Feishu (Lark) message monitoring and triage daemon for Mino.

`mino-radar` runs **100% on your own machine**:
- Consumes Feishu group messages locally via official `lark-cli event consume im.message.receive_v1` (or `--source stdin`).
- Stores raw chat history and pending approvals in a local SQLite ledger (`~/.local/share/mino/radar.db`).
- Drops pure noise (`收到` / `OK` / `+1` / emojis / bot self-messages) locally with **0 HTTP calls to MinoNexus** and **0 LLM calls**.
- Triages all 5 intents (`stage_signal`, `test_request`, `bug_report`, `record_only`, `noise`) and all 10 delivery stages (`kickoff` → `release_verify`) using a fast CN/EN rule engine, with an optional local OpenAI-compatible LLM layer that falls back safely to rules.
- Sends only distilled business updates to cloud MinoNexus (`/delivery-board/...` and `POST /fabric/runs` with deterministic `client_request_id = "radar-<message_id>"`).

## Installation

```sh
curl -fsSL https://raw.githubusercontent.com/Cpc0101/mino/main/radar/install.sh | bash
```

Or install directly from this repository with `pipx`, `uv tool`, or `python3 -m pip install ./radar`.

## Quickstart

### 1. Initialize config

```sh
mino-radar init --project-id proj_xxx --chat-id oc_xxx
```

This creates `~/.config/mino/radar.json` (`0600` permissions). Export your Nexus bearer token (recommended instead of storing plaintext in config):

```sh
export MINO_NEXUS_TOKEN="your-nexus-token"
```

Optional: configure your own OpenAI-compatible endpoint under `llm` (`base_url`, `api_key_env`, `model`). Leaving `llm.base_url` empty runs in zero-LLM deterministic rule mode.

### 2. Verify readiness

```sh
mino-radar check --json
```

Checks `lark-cli` availability, config validity, local SQLite writability, Nexus `/health` reachability, and LLM status.

### 3. Watch Feishu messages locally

```sh
# Consume live events via official lark-cli (auto-reconnects on transient drops)
mino-radar watch

# Or pipe NDJSON Feishu events from stdin
cat events.ndjson | mino-radar watch --source stdin --json
```

### 4. Review & approve pending triggers

In `confirm` mode (default), high-confidence milestone/bug signals sync directly to the Delivery Board while `test_request` / handover / retest messages queue locally as `pending_confirm`:

```sh
mino-radar inbox --status pending_confirm
mino-radar approve 12 --run        # sync to board + dispatch POST /fabric/runs
mino-radar approve 12              # sync to board only
mino-radar dismiss 12              # dismiss locally (0 Nexus calls)
```

In `auto_run` mode (or when `release_bot_ids` / `auto_run_keywords` match), `mino-radar` automatically syncs to the Delivery Board and dispatches `POST /fabric/runs` with `requirement_uid`, `stage_tag`, and `client_request_id = "radar-<message_id>"`.

## Watch Modes

| Mode | Behavior |
| --- | --- |
| `confirm` (default) | Auto-records high-confidence (`>= 0.85`) non-test signals; holds `test_request` / handover / retest locally for `approve [--run]` or `dismiss` |
| `record` | Records signals to the Nexus Delivery Board without dispatching `fabric_run` (unless `release_bot_ids` or `auto_run_keywords` match) |
| `auto_run` | Auto-records and automatically dispatches `POST /fabric/runs` on `test_request` signals |

## Environment Variables

| Variable | Purpose |
| --- | --- |
| `MINO_RADAR_CONFIG` | Override config file path (default `~/.config/mino/radar.json`) |
| `MINO_RADAR_DB` | Override local SQLite ledger path (default `~/.local/share/mino/radar.db`) |
| `MINO_NEXUS_TOKEN` | Default env var for `nexus.token_env` |
| `OPENAI_API_KEY` | Default env var for `llm.api_key_env` |

## Tests

```sh
PYTHONPATH=radar python3 -m unittest discover -s radar/tests -v
```
