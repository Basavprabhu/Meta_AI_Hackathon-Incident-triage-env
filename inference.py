"""
Inference Script — Production Incident Triage Environment
=========================================================

MANDATORY VARIABLES:
    API_BASE_URL   The API endpoint for the LLM.
    MODEL_NAME     The model identifier to use for inference.
    HF_TOKEN       Your Hugging Face / API key.
    LOCAL_IMAGE_NAME (optional) Docker image name if using from_docker_image()

STDOUT FORMAT (strict — evaluator parses these lines):
    [START] task=<task_name> env=incident_triage model=<model_name>
    [STEP]  step=<n> action=<action_str> reward=<0.00> done=<true|false> error=<msg|null>
    [END]   success=<true|false> steps=<n> score=<0.00> rewards=<r1,r2,...,rn>

All other output (debug, summaries, separators) goes to STDERR only.
"""

import os
import sys
import json
import traceback

from openai import OpenAI

# ── Environment Variables ────────────────────────────────────────────

API_BASE_URL = os.getenv("API_BASE_URL") or "https://router.huggingface.co/v1"
API_KEY = os.getenv("HF_TOKEN") or os.getenv("API_KEY")
MODEL_NAME = os.environ.get("MODEL_NAME", "Qwen/Qwen2.5-72B-Instruct")
LOCAL_IMAGE_NAME = os.getenv("LOCAL_IMAGE_NAME")
BENCHMARK = "incident_triage"

# ── Task configuration ───────────────────────────────────────────────

TASKS = [
    {"name": "easy",   "max_steps": 15, "max_total_reward": 1.0},
    {"name": "medium", "max_steps": 25, "max_total_reward": 1.0},
    {"name": "hard",   "max_steps": 35, "max_total_reward": 1.0},
]

# Temperature=0.0 for full determinism (same model → same output every run)
TEMPERATURE = 0.0
MAX_TOKENS = 1024
SUCCESS_SCORE_THRESHOLD = 0.5

# ── System Prompt ────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are an expert Site Reliability Engineer (SRE) responding to a production incident.
You have access to diagnostic tools to investigate and resolve the issue.

Available tools:
- view_alerts(): View all active alerts
- check_service(name): Check service status and health
- check_logs(name): View recent log entries
- check_metrics(name): View CPU, memory, latency, error rate
- check_config(name): View service configuration
- update_config(name, key, value): Update a config value
- restart_service(name): Restart a service
- rollback_service(name): Rollback to previous deployment
- run_diagnostic(name, check): Run diagnostic (connectivity/disk/memory/cpu/dns/ssl)
- test_service(name): Test if a service is responding

Services: api-gateway, auth-service, user-service, payment-service, database, load-balancer, message-queue, redis-cache

Strategy:
1. Start by viewing alerts to understand what's happening
2. Investigate suspicious services by checking logs and metrics
3. Look for root causes, not just symptoms
4. Apply a fix (restart, rollback, or config change)
5. Always verify your fix worked by testing the service

Respond with EXACTLY ONE tool call per turn. Think step by step about what to investigate next.
Be methodical — don't restart services without understanding the root cause first."""

# ── Tool Schema for OpenAI Function Calling ──────────────────────────

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "view_alerts",
            "description": "View all active PagerDuty-style alerts with severity and status",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_service",
            "description": "Check the current status and key metrics of a service",
            "parameters": {
                "type": "object",
                "properties": {"name": {"type": "string", "description": "Service name"}},
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_logs",
            "description": "View recent timestamped log entries for a service",
            "parameters": {
                "type": "object",
                "properties": {"name": {"type": "string", "description": "Service name"}},
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_metrics",
            "description": "View detailed performance metrics for a service",
            "parameters": {
                "type": "object",
                "properties": {"name": {"type": "string", "description": "Service name"}},
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_config",
            "description": "View the configuration key-value pairs of a service",
            "parameters": {
                "type": "object",
                "properties": {"name": {"type": "string", "description": "Service name"}},
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_config",
            "description": "Update a configuration value for a service",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Service name"},
                    "key": {"type": "string", "description": "Config key"},
                    "value": {"type": "string", "description": "New value"},
                },
                "required": ["name", "key", "value"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "restart_service",
            "description": "Restart a service",
            "parameters": {
                "type": "object",
                "properties": {"name": {"type": "string", "description": "Service name"}},
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "rollback_service",
            "description": "Rollback a service to its previous deployment version",
            "parameters": {
                "type": "object",
                "properties": {"name": {"type": "string", "description": "Service name"}},
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_diagnostic",
            "description": "Run a diagnostic check on a service (connectivity/disk/memory/cpu/dns/ssl)",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Service name"},
                    "check": {"type": "string", "description": "Diagnostic type"},
                },
                "required": ["name", "check"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "test_service",
            "description": "Test if a service is responding correctly",
            "parameters": {
                "type": "object",
                "properties": {"name": {"type": "string", "description": "Service name"}},
                "required": ["name"],
            },
        },
    },
]


# ── Environment Setup ────────────────────────────────────────────────

def create_environment():
    """Create the environment — direct import (no server needed)."""
    from server.environment import IncidentTriageEnvironment
    return IncidentTriageEnvironment()


def env_reset(env, task_name, seed=0):
    """Reset the environment for a specific task with optional seed."""
    return env.reset(task_name=task_name, seed=seed)


def env_step(env, tool_name, arguments):
    """Execute a tool call via MCP."""
    from openenv.core.env_server.mcp_types import CallToolAction
    action = CallToolAction(tool_name=tool_name, arguments=arguments)
    return env.step(action)


# ── Agent Loop ───────────────────────────────────────────────────────

def run_task(env, client, task_cfg):
    """Run a single task using the LLM agent.

    Returns:
        (score: float, rewards: list[float])
    """
    task_name = task_cfg["name"]
    max_steps = task_cfg["max_steps"]
    max_total_reward = task_cfg["max_total_reward"]

    rewards = []
    last_error = None
    obs = None

    # Reset environment (seed=0 for reproducible baseline)
    obs = env_reset(env, task_name, seed=0)
    scenario = obs.metadata.get("scenario", "No scenario description.")

    # Emit [START] to stdout only
    print(f"[START] task={task_name} env={BENCHMARK} model={MODEL_NAME}", flush=True)

    # All debug output goes to stderr
    print(f"[DEBUG] Starting task={task_name} max_steps={max_steps}", file=sys.stderr, flush=True)

    # Build initial conversation
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"INCIDENT REPORT:\n\n{scenario}\n\nBegin your investigation."},
    ]

    for step_num in range(1, max_steps + 1):
        try:
            # Call LLM
            response = client.chat.completions.create(
                model=MODEL_NAME,
                messages=messages,
                tools=TOOLS,
                tool_choice="auto",
                temperature=TEMPERATURE,
                max_tokens=MAX_TOKENS,
            )

            msg = response.choices[0].message

            # If no tool call, nudge the model
            if not msg.tool_calls or len(msg.tool_calls) == 0:
                messages.append({"role": "assistant", "content": msg.content or ""})
                messages.append({
                    "role": "user",
                    "content": "Please use one of the available tools to continue investigating. Respond with a tool call.",
                })
                continue

            tool_call = msg.tool_calls[0]
            fn_name = tool_call.function.name
            fn_args = json.loads(tool_call.function.arguments) if tool_call.function.arguments else {}

            # Execute in environment
            obs = env_step(env, fn_name, fn_args)

            reward = obs.reward
            done = obs.done
            result_text = obs.metadata.get("result", str(obs.metadata))
            last_error = obs.metadata.get("error", None)

            rewards.append(reward)

            # Format action string
            args_str = ", ".join(f"{k}='{v}'" for k, v in fn_args.items())
            action_str = f"{fn_name}({args_str})"

            # [STEP] goes to stdout
            print(
                f"[STEP] step={step_num} action={action_str} "
                f"reward={reward:.2f} done={'true' if done else 'false'} "
                f"error={last_error if last_error else 'null'}",
                flush=True,
            )

            # Add to conversation
            messages.append({
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": tool_call.id,
                        "type": "function",
                        "function": {
                            "name": fn_name,
                            "arguments": json.dumps(fn_args),
                        },
                    }
                ],
            })
            messages.append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": result_text,
            })

            if done:
                break

        except Exception as e:
            last_error = str(e)
            rewards.append(0.0)
            print(
                f"[STEP] step={step_num} action=error reward=0.00 "
                f"done=false error={last_error}",
                flush=True,
            )
            print(f"[DEBUG] Exception at step {step_num}: {e}", file=sys.stderr, flush=True)
            break

    # Compute final score
    # score = final grade from environment (Δgrade-aligned, already in [0,1])
    grade = obs.metadata.get("grade", 0.0) if obs else 0.0
    # Normalise cumulative step rewards as an alternative score measure
    cumulative = sum(rewards)
    score = min(max(round(cumulative, 4), 0.0), 1.0) if max_total_reward > 0 else grade
    score = min(max(score, 0.0), 1.0)
    success = score >= SUCCESS_SCORE_THRESHOLD

    rewards_str = ",".join(f"{r:.2f}" for r in rewards)

    # [END] goes to stdout — includes required score= field
    print(
        f"[END] success={'true' if success else 'false'} steps={len(rewards)} "
        f"score={score:.2f} rewards={rewards_str}",
        flush=True,
    )

    # Summary to stderr only
    status = "PASS" if success else "FAIL"
    print(
        f"[DEBUG] {task_name:8s} | grade={grade:.2f} score={score:.2f} "
        f"steps={len(rewards):2d} | {status}",
        file=sys.stderr, flush=True,
    )

    return score, rewards


# ── Main ─────────────────────────────────────────────────────────────

def main():
    if not API_KEY:
        print("ERROR: Set HF_TOKEN or API_KEY environment variable", file=sys.stderr)
        sys.exit(1)

    print(f"[DEBUG] API_BASE_URL={API_BASE_URL}", file=sys.stderr, flush=True)
    print(f"[DEBUG] MODEL_NAME={MODEL_NAME}", file=sys.stderr, flush=True)

    # Create OpenAI client
    client = OpenAI(base_url=API_BASE_URL, api_key=API_KEY)

    # Create environment
    env = create_environment()

    results = {}
    for task_cfg in TASKS:
        try:
            score, rewards = run_task(env, client, task_cfg)
            results[task_cfg["name"]] = {"score": score, "steps": len(rewards)}
        except Exception as e:
            task_name = task_cfg["name"]
            print(f"[END] success=false steps=0 score=0.00 rewards=", flush=True)
            results[task_name] = {"score": 0.0, "steps": 0, "error": str(e)}
            print(f"[DEBUG] Task {task_name} failed: {e}", file=sys.stderr, flush=True)
            traceback.print_exc(file=sys.stderr)

    # Final summary table to stderr only
    print("\n[DEBUG] ══════════ BASELINE RESULTS ══════════", file=sys.stderr)
    for task_name, result in results.items():
        score = result.get("score", 0.0)
        steps = result.get("steps", 0)
        status = "PASS" if score >= SUCCESS_SCORE_THRESHOLD else "FAIL"
        print(
            f"[DEBUG] {task_name:8s} | Score: {score:.2f} | Steps: {steps:2d} | {status}",
            file=sys.stderr,
        )
    print("[DEBUG] ════════════════════════════════════════", file=sys.stderr)


if __name__ == "__main__":
    main()
