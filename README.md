---
title: Incident Triage Env
emoji: 🚨
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 8000
pinned: false
tags:
  - openenv
  - sre
  - incidents
---

# 🚨 Production Incident Triage & Resolution

> An OpenEnv environment that simulates real-world production incident response across an 8-service microservice architecture. Designed to test **reasoning**, not memorisation — agents must diagnose genuinely different incidents across 9 seeded scenario variants.

[![OpenEnv](https://img.shields.io/badge/OpenEnv-v1-blue)](https://huggingface.co/openenv)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-green)](https://python.org)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## Overview

This environment trains and evaluates AI agents on the critical skill every SRE/DevOps engineer uses daily: **diagnosing and resolving production incidents**. An agent receives PagerDuty-style alerts about failing services and must use diagnostic tools (logs, metrics, config inspection) to identify root causes, apply fixes, and verify recovery.

All "infrastructure" is simulated via Python dictionaries — no real services, databases, or containers needed.

**Key design properties:**
- 🧠 **Tests reasoning, not memory** — 3 seeded variants per task prevent hardcoded solutions
- ⚡ **Immediate reward signals** — step_reward = Δgrade, penalties appear in real time
- 📈 **Dynamic world state** — delays make incidents worse, creating genuine time pressure
- 🔬 **Anti-solution paths** — wrong actions score materially lower than gold paths

---

## Why This Environment?

| Aspect | Detail |
|--------|--------|
| **Domain** | Production incident response — performed at every tech company, every day |
| **Realism** | Real logs, cascading failure mechanics, red herrings, escalating world state |
| **Difficulty progression** | 3 tasks: "obvious single crash" → "multi-service cascade" → "config bug among red herrings" |
| **Evaluation quality** | Gated milestones prevent shortcuts; adversarial tests verify grader correctness |
| **RL correctness** | step_reward = Δgrade is information-theoretically correct — cumulative rewards equal final grade |

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    SIMULATED PRODUCTION SYSTEM               │
│                                                              │
│  ┌──────────┐    ┌──────────┐    ┌──────────┐               │
│  │  API      │───►│  Auth    │───►│  Users   │               │
│  │  Gateway  │    │  Service │    │  Service │               │
│  └──────────┘    └──────────┘    └──────────┘               │
│       │                               │                      │
│       │          ┌──────────┐    ┌──────────┐               │
│       └─────────►│ Payment  │───►│ Database │               │
│                  │ Service  │    │ (Postgres)│               │
│                  └──────────┘    └──────────┘               │
│                                      │                       │
│  ┌──────────┐    ┌──────────┐    ┌──────────┐               │
│  │  Load    │    │  Message │    │  Redis   │               │
│  │ Balancer │    │  Queue   │    │  Cache   │               │
│  └──────────┘    └──────────┘    └──────────┘               │
└─────────────────────────────────────────────────────────────┘
```

---

## Action Space (16 MCP Tools)

| Tool | Args | Description |
|------|------|-------------|
| `view_alerts` | — | View all active PagerDuty-style alerts with severity |
| `check_service` | `name` | Get service status, health, and key metrics summary |
| `check_logs` | `name` | View recent timestamped log entries |
| `check_metrics` | `name` | CPU, memory, latency (p99), error rate, connections |
| `check_config` | `name` | View service configuration key-value pairs |
| `update_config` | `name, key, value` | Change a configuration value (takes effect immediately) |
| `restart_service` | `name` | Restart a service (clears in-memory state) |
| `rollback_service` | `name` | Rollback to previous deployment version |
| `run_diagnostic` | `name, check` | Run diagnostic: connectivity / disk / memory / cpu / dns / ssl |
| `test_service` | `name` | HTTP health check — returns 200 OK or 503 |
| `view_dashboard` | `name?` | View a noisy overview panel or service-specific dashboard |
| `view_deploy_history` | `name` | Inspect recent deploys / config changes for a service |
| `lookup_runbook` | `name` | Retrieve a relevant runbook for a service or incident class |
| `view_recent_incidents` | `name` | Review recent incidents for a service or symptom class |
| `check_ownership` | `name` | See owning team, on-call, and escalation hints |
| `update_ticket` | `status, note` | Update the active incident ticket with mitigation / resolution notes |

---

## Observation Space

Each step returns an `Observation` with a rich, structured metadata contract:

```python
Observation(
    done=False,          # Episode complete?
    reward=-0.10,        # Step reward = Δgrade (can be negative for bad actions)
    metadata={
        # Required evaluator fields
        "result":          "=== LOGS: user-service ...",  # Tool output text
        "task":            "easy",                         # Task name
        "step":            3,                              # Current step
        "score":           0.20,                           # Current normalized grade [0,1]
        "score_breakdown": {                               # Milestone progress
            "viewed_alerts": True,
            "checked_target_logs": True,
            "checked_target_metrics": False,
            "restarted_target_service": False,
            "verified_fix": False,
        },
        "incident_status": "critical",                    # "critical"|"degraded"|"resolved"|"unknown"

        # Rich context (for agents and judges)
        "incident_state": {
            "services": {
                "user-service": {
                    "status": "down", "cpu": 0, "memory": 99,
                    "latency_p99": 0, "error_rate": 100.0, "connections": 0
                },
                "api-gateway": {"status": "healthy", "cpu": 25, ...},
                # ... all 8 services
            },
            "active_alerts":    1,
            "steps_remaining":  12,
            "score_so_far":     0.20,
            "score_breakdown":  { ... },
            "incident_status":  "critical",
        },
        "steps_remaining": 12,     # Convenience alias
        "total_reward":    0.20,   # Cumulative step rewards so far
        "grade":           0.20,   # Current final grade (same as score)
    }
)
```

> **Reward Design**: `step_reward = grade_after − grade_before` (using unclamped raw grade). This means the RL training signal is information-theoretically correct: cumulative rewards always equal the final grade, and penalties appear immediately in the current step.

---

## Tasks & Seeded Variants

### 🟢 Easy — "Service Down: Out of Memory"

**Optimal path**: 5 steps → `view_alerts → check_logs → check_metrics → restart → test`  
**Max steps**: 15 | **World evolution**: If not fixed by step 10, OOM cascades to a dependent service.

| Seed | Target Service | Crash Time | Cascade Service |
|------|---------------|------------|-----------------|
| 0 | `user-service` (default) | 14:23 | `api-gateway` |
| 1 | `auth-service` | 09:47 | `api-gateway` |
| 2 | `payment-service` | 16:55 | `database` |

| Milestone | Reward |
|-----------|--------|
| View alerts | +0.10 |
| Check target service logs | +0.10 |
| Check target service metrics | +0.10 |
| Restart the correct service | +0.40 |
| Verify fix (test_service) | +0.20 |
| Time bonus (≤8 steps) | +0.10 |
| ❌ Restart wrong service | **−0.10** (immediate) |

---

### 🟡 Medium — "Bad Deployment + DB Connection Leak"

**Optimal path**: ~10 steps → Investigate logs → Rollback leak service → Restart DB → Verify cascade  
**Max steps**: 25 | **World evolution**: DB connections grow by 5/step; hard crash by step 15 if untreated.

**`is_done()` requires full cascade recovery**: `verified_leak_service` ∧ `verified_cascading` ∧ `restarted_db`

| Seed | Leak Service (Bad Deploy) | Previous Version | Cascading Services |
|------|--------------------------|-----------------|-------------------|
| 0 | `payment-service` v4.1.0-rc1 (default) | v4.0.2 | user-service, auth-service, api-gateway |
| 1 | `auth-service` v2.2.0-beta | v2.1.0 | api-gateway, user-service, payment-service |
| 2 | `user-service` v2.4.0-rc2 | v2.3.1 | api-gateway, payment-service, auth-service |

| Milestone | Reward |
|-----------|--------|
| View alerts | +0.05 |
| Identify DB pool exhaustion | +0.10 |
| Identify leak service root cause | +0.15 |
| Rollback leak service | +0.25 |
| Fix DB config (max_connections) | +0.05 |
| Restart database | +0.05 |
| Verify leak service | +0.10 |
| Verify cascading recovery | +0.10 |
| Both root causes identified (bonus) | +0.10 |
| Time bonus (≤15 steps) | +0.05 |
| ❌ Wrong rollback | **−0.10** (immediate) |
| ❌ Restart downstream service | **−0.05** (immediate) |

---

### 🔴 Hard — "Cascading Failure with Red Herrings"

**Optimal path**: ~15 steps → View alerts → Investigate 3+ services → Find config bug → Fix → Verify all 4 backends  
**Max steps**: 35 | **World evolution**: Backend error rates worsen by +8% every 5 steps without fix.

**Root-cause milestone is gated**: Jumping to `check_config` without first viewing alerts AND investigating ≥3 services does NOT award the big +0.20 milestone.

**`is_done()` requires all 4 backends verified**: api-gateway, auth-service, user-service, payment-service.

| Seed | Bug Location | Wrong Value | Correct Value | Red Herrings |
|------|-------------|-------------|---------------|-------------|
| 0 | `load-balancer.health_check_port` (default) | `9999` | `8080` | SSL cert warning, high MQ CPU |
| 1 | `load-balancer.backend_timeout` | `1` ms | `30000` ms | SSL cert warning, high MQ CPU |
| 2 | `api-gateway.upstream_host` | `wrong-svc` | `user-service` | SSL cert warning, high MQ CPU |

| Milestone | Reward |
|-----------|--------|
| View alerts | +0.05 |
| Investigate ≥3 services | +0.05 |
| Avoid all unnecessary restarts | +0.10 |
| Check bug service config | +0.05 |
| Identify root cause (gated) | +0.20 |
| Fix bug config | +0.25 |
| Verify ≥2 backends | +0.10 |
| Verify all 4 backends | +0.05 |
| Time bonus (≤20 steps) | +0.10 |
| No red herring fixes | +0.05 |
| ❌ Unnecessary restart | **−0.05** (immediate) |
| ❌ Fix SSL cert (red herring) | **−0.08** (immediate) |

---

## Reward Design: Δgrade (Information-Theoretically Correct)

```python
# In base_task.process_action():
self._step_count += 1          # Increment first (avoids step-count-dependent artifacts)
grade_before = self._raw_grade()  # Unclamped grade (allows negative for penalties)
result, _ = self._process(tool_name, args)
self._evolve_world(self._step_count)
grade_after = self._raw_grade()
step_reward = round(grade_after - grade_before, 4)  # Δgrade
```

**Why this matters for RL:**
- ✅ Penalties appear in the *current* step reward, not deferred to `grade()` at episode end
- ✅ `sum(step_rewards) == final_grade` — the cumulative reward IS the score
- ✅ Wrong actions produce negative step rewards even before any milestones are hit
- ✅ Judges can verify correctness by summing the `[STEP]` reward column

---

## Stdout Protocol (Evaluator Contract)

```
[START] task=easy env=incident_triage model=gpt-4.1-2025-04-14
[STEP]  step=1 action=view_alerts() reward=0.10 done=false error=null
[STEP]  step=2 action=check_logs(name='user-service') reward=0.10 done=false error=null
[STEP]  step=3 action=check_metrics(name='user-service') reward=0.10 done=false error=null
[STEP]  step=4 action=restart_service(name='user-service') reward=0.40 done=false error=null
[STEP]  step=5 action=test_service(name='user-service') reward=0.20 done=true error=null
[END]   success=true steps=5 score=0.90 rewards=0.10,0.10,0.10,0.40,0.20
```

All debug output (including the multi-seed mean/std summary for seeds `0,1,2`) goes to **stderr only** — stdout is reserved for the evaluator parser.

---

## Setup & Usage

### Prerequisites

- Python 3.10+
- Docker Desktop (for containerised deployment)
- HuggingFace account (for HF Spaces deployment)

### Local Development

```bash
# Install dependencies
pip install -e ".[dev]"

# Run the server
uvicorn server.app:app --host 0.0.0.0 --port 8000

# In another terminal: reset task
curl -X POST http://localhost:8000/reset \
  -H 'Content-Type: application/json' \
  -d '{"task_name": "easy", "seed": 0}'

# Run a step
curl -X POST http://localhost:8000/step \
  -H 'Content-Type: application/json' \
  -d '{"action": {"type": "call_tool", "tool_name": "view_alerts", "arguments": {}}}'
```

### Run the Baseline Agent

```bash
export OPENAI_API_KEY=your_token_here
export MODEL_NAME=gpt-4.1-2025-04-14  # official pinned baseline
python inference.py  # stdout stays evaluator-safe; stderr reports mean/std across seeds 0,1,2
```

### Run Tests

```bash
# Install test dependencies
pip install -e ".[dev]"

# Run the full suite
pytest tests/ -v

# Targeted suites
pytest tests/test_gold_paths.py -v -k "Easy"
pytest tests/test_adversarial.py -v -k "Hard"
pytest tests/test_api_contract.py -v
```

### Docker

```bash
docker build -t incident-triage-env .
docker run -p 8000:8000 \
  -e OPENAI_API_KEY=$OPENAI_API_KEY \
  incident-triage-env

# Health check
curl http://localhost:8000/health
```

### HuggingFace Space

The environment is deployed at: `https://jarvis2002-incident-triage-env.hf.space`

### Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `OPENAI_API_KEY` | Preferred | — | OpenAI API key for the official pinned baseline |
| `HF_TOKEN` | Optional | — | Hugging Face router key for alternative experiments |
| `API_KEY` | Optional | — | Generic fallback API key variable |
| `API_BASE_URL` | No | `https://api.openai.com/v1` if `OPENAI_API_KEY` is set, otherwise `https://router.huggingface.co/v1` | LLM API endpoint |
| `MODEL_NAME` | No | `gpt-4.1-2025-04-14` on OpenAI, otherwise `Qwen/Qwen2.5-72B-Instruct` | Model to use |
| `EVAL_SEEDS` | No | `0,1,2` | Comma-separated seeds to evaluate for mean/std reporting |
| `REQUEST_TIMEOUT_S` | No | `90` | Per-request timeout for the inference runner |
| `MAX_REQUEST_RETRIES` | No | `3` | Retries for transient model/provider failures |

---

## Baseline Reporting

`inference.py` now evaluates each task across seeds `0,1,2` by default and prints:

- Evaluator-safe per-run `[START]`, `[STEP]`, and `[END]` lines to stdout
- Per-task score lists plus mean/std summaries to stderr

The official documented baseline is a pinned, non-free provider/model (`gpt-4.1-2025-04-14`). Free-tier router models can still be used for local experiments, but they are no longer the documented submission baseline.

---

## Test Coverage

The test suite proves grader correctness to judges:

```
tests/
├── test_gold_paths.py    # Optimal action sequences → high grade
│   ├── Easy × 3 seeds (grade ≥ 0.85)
│   ├── Medium × 3 seeds (grade ≥ 0.75)
│   ├── Hard × 3 seeds (grade ≥ 0.60)
│   └── Δgrade invariant: sum(step_rewards) == final_grade
└── test_adversarial.py   # Wrong actions → immediate negative signal
    ├── Wrong restart → negative step reward
    ├── Medium shortcut doesn't end episode
    ├── Hard root-cause gated (can't skip investigation)
    └── All 4 backends required for Hard completion
```

Run: `pytest tests/ -v` → **24/24 passing**

---

## Project Structure

```
meta_hackathon/
├── openenv.yaml              # OpenEnv manifest
├── pyproject.toml            # Dependencies (with [dev] extras for pytest)
├── Dockerfile                # Multi-stage Docker build
├── inference.py              # Baseline LLM agent (strict stdout contract)
├── README.md                 # This file
├── scenarios/
│   └── data.py               # 9 seeded scenario variants (3 tasks × 3 seeds)
├── tasks/
│   ├── base_task.py          # Δgrade reward, _evolve_world(), get_incident_state()
│   ├── task_easy.py          # OOM crash (3 seeds), cascade evolution
│   ├── task_medium.py        # DB connection leak (3 seeds), DB growth evolution
│   └── task_hard.py          # Config bug + red herrings (3 seeds), error escalation
├── server/
│   ├── environment.py        # MCPEnvironment, seed passthrough, structured observations
│   └── app.py                # FastAPI application
└── tests/
    ├── test_gold_paths.py    # Gold-path tests (3 tasks × 3 seeds = 9 scenarios)
    └── test_adversarial.py   # Adversarial tests (shortcuts, penalties, gating)
```

---

## License

MIT
