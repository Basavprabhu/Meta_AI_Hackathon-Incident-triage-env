"""Inference runner for the incident triage environment."""

from __future__ import annotations

import json
import os
import statistics
import sys
import time
import traceback
from dataclasses import dataclass

from openai import APIConnectionError, APIStatusError, APITimeoutError, OpenAI, RateLimitError


OPENAI_BASE_URL = "https://api.openai.com/v1"
HF_ROUTER_BASE_URL = "https://router.huggingface.co/v1"
BENCHMARK = "incident_triage"
SUCCESS_SCORE_THRESHOLD = 0.5
TEMPERATURE = 0.0
MAX_TOKENS = 1024


def _parse_seeds(raw: str) -> tuple[int, ...]:
    seeds = []
    for part in raw.split(","):
        part = part.strip()
        if part:
            seeds.append(int(part))
    return tuple(seeds or [0, 1, 2])


API_KEY = (
    os.getenv("OPENAI_API_KEY")
    or os.getenv("HF_TOKEN")
    or os.getenv("API_KEY")
)
API_BASE_URL = os.getenv("API_BASE_URL") or (
    OPENAI_BASE_URL if os.getenv("OPENAI_API_KEY") else HF_ROUTER_BASE_URL
)
MODEL_NAME = os.getenv(
    "MODEL_NAME",
    "gpt-4.1-2025-04-14" if API_BASE_URL == OPENAI_BASE_URL else "Qwen/Qwen2.5-72B-Instruct",
)
REQUEST_TIMEOUT_S = float(os.getenv("REQUEST_TIMEOUT_S", "90"))
MAX_REQUEST_RETRIES = int(os.getenv("MAX_REQUEST_RETRIES", "3"))
RETRY_BACKOFF_S = float(os.getenv("RETRY_BACKOFF_S", "2.0"))
EVAL_SEEDS = _parse_seeds(os.getenv("EVAL_SEEDS", "0,1,2"))

TASKS = [
    {"name": "easy", "max_steps": 15},
    {"name": "medium", "max_steps": 25},
    {"name": "hard", "max_steps": 35},
]

SYSTEM_PROMPT = """You are an expert site reliability engineer responding to a production incident.
Use the available tools to investigate the incident methodically and resolve the real root cause.

Tooling includes direct service inspection plus operational context:
- view_alerts
- check_service
- check_logs
- check_metrics
- check_config
- update_config
- restart_service
- rollback_service
- run_diagnostic
- test_service
- view_dashboard
- view_deploy_history
- lookup_runbook
- view_recent_incidents
- check_ownership
- update_ticket

Rules:
1. Respond with exactly one tool call per turn.
2. Start with alerts or dashboard context before changing anything.
3. Review recent changes or ownership context before relying on restarts or rollbacks.
4. Verify fixes with test_service after mitigation.
5. Use update_ticket when you have a clear mitigation or resolution update."""

TOOLS = [
    {"type": "function", "function": {"name": "view_alerts", "description": "View all active alerts", "parameters": {"type": "object", "properties": {}, "required": []}}},
    {"type": "function", "function": {"name": "check_service", "description": "Check service health and summary metrics", "parameters": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}}},
    {"type": "function", "function": {"name": "check_logs", "description": "Inspect recent service logs", "parameters": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}}},
    {"type": "function", "function": {"name": "check_metrics", "description": "Inspect detailed metrics for a service", "parameters": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}}},
    {"type": "function", "function": {"name": "check_config", "description": "Inspect current service configuration", "parameters": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}}},
    {"type": "function", "function": {"name": "update_config", "description": "Update a service configuration value", "parameters": {"type": "object", "properties": {"name": {"type": "string"}, "key": {"type": "string"}, "value": {"type": "string"}}, "required": ["name", "key", "value"]}}},
    {"type": "function", "function": {"name": "restart_service", "description": "Restart a service", "parameters": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}}},
    {"type": "function", "function": {"name": "rollback_service", "description": "Rollback a service deployment", "parameters": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}}},
    {"type": "function", "function": {"name": "run_diagnostic", "description": "Run a targeted diagnostic", "parameters": {"type": "object", "properties": {"name": {"type": "string"}, "check": {"type": "string"}}, "required": ["name", "check"]}}},
    {"type": "function", "function": {"name": "test_service", "description": "Verify a service health check", "parameters": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}}},
    {"type": "function", "function": {"name": "view_dashboard", "description": "View a noisy dashboard summary or service panel", "parameters": {"type": "object", "properties": {"name": {"type": "string"}}, "required": []}}},
    {"type": "function", "function": {"name": "view_deploy_history", "description": "Inspect recent deploy and change history for a service", "parameters": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}}},
    {"type": "function", "function": {"name": "lookup_runbook", "description": "Lookup an incident runbook", "parameters": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}}},
    {"type": "function", "function": {"name": "view_recent_incidents", "description": "Inspect recent incidents for a service or incident class", "parameters": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}}},
    {"type": "function", "function": {"name": "check_ownership", "description": "Inspect owner and escalation details for a service", "parameters": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}}},
    {"type": "function", "function": {"name": "update_ticket", "description": "Update the active incident ticket", "parameters": {"type": "object", "properties": {"status": {"type": "string"}, "note": {"type": "string"}}, "required": ["status", "note"]}}},
]


@dataclass
class TaskRunResult:
    task: str
    seed: int
    score: float
    steps: int
    success: bool


def create_environment():
    from server.environment import IncidentTriageEnvironment

    return IncidentTriageEnvironment()


def env_reset(env, task_name: str, seed: int):
    return env.reset(task_name=task_name, seed=seed)


def env_step(env, tool_name: str, arguments: dict):
    from server.models import IncidentAction

    return env.step(IncidentAction(tool_name=tool_name, arguments=arguments))


def create_client() -> OpenAI:
    return OpenAI(base_url=API_BASE_URL, api_key=API_KEY, timeout=REQUEST_TIMEOUT_S, max_retries=0)


def request_completion(client: OpenAI, messages: list[dict]) -> object:
    for attempt in range(1, MAX_REQUEST_RETRIES + 2):
        try:
            return client.chat.completions.create(
                model=MODEL_NAME,
                messages=messages,
                tools=TOOLS,
                tool_choice="auto",
                parallel_tool_calls=False,
                temperature=TEMPERATURE,
                max_tokens=MAX_TOKENS,
                timeout=REQUEST_TIMEOUT_S,
            )
        except (APITimeoutError, APIConnectionError, RateLimitError) as exc:
            if attempt > MAX_REQUEST_RETRIES:
                raise
            sleep_s = RETRY_BACKOFF_S * (2 ** (attempt - 1))
            print(f"[DEBUG] transient request error on attempt {attempt}: {exc}; retrying in {sleep_s:.1f}s", file=sys.stderr, flush=True)
            time.sleep(sleep_s)
        except APIStatusError as exc:
            status_code = getattr(exc, "status_code", None)
            if status_code is None or status_code < 500 or attempt > MAX_REQUEST_RETRIES:
                raise
            sleep_s = RETRY_BACKOFF_S * (2 ** (attempt - 1))
            print(f"[DEBUG] upstream {status_code} on attempt {attempt}: {exc}; retrying in {sleep_s:.1f}s", file=sys.stderr, flush=True)
            time.sleep(sleep_s)


def run_task_seed(task_cfg: dict, seed: int, client: OpenAI) -> TaskRunResult:
    task_name = task_cfg["name"]
    max_steps = task_cfg["max_steps"]
    env = create_environment()
    rewards: list[float] = []
    obs = None

    try:
        obs = env_reset(env, task_name, seed=seed)
        scenario = getattr(obs.metadata, "scenario", None) or obs.metadata.result
        print(f"[START] task={task_name} env={BENCHMARK} model={MODEL_NAME}", flush=True)
        print(f"[DEBUG] starting task={task_name} seed={seed} max_steps={max_steps}", file=sys.stderr, flush=True)

        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"INCIDENT REPORT:\n\n{scenario}\n\nBegin your investigation."},
        ]

        for step_num in range(1, max_steps + 1):
            try:
                response = request_completion(client, messages)
                msg = response.choices[0].message

                if not msg.tool_calls:
                    messages.append({"role": "assistant", "content": msg.content or ""})
                    messages.append({"role": "user", "content": "Use exactly one available tool to continue the investigation."})
                    continue

                tool_call = msg.tool_calls[0]
                fn_name = tool_call.function.name
                fn_args = json.loads(tool_call.function.arguments) if tool_call.function.arguments else {}
                obs = env_step(env, fn_name, fn_args)

                reward = float(obs.reward or 0.0)
                done = bool(obs.done)
                error = obs.metadata.error
                result_text = obs.metadata.result
                rewards.append(reward)

                args_str = ", ".join(f"{key}='{value}'" for key, value in fn_args.items())
                action_str = f"{fn_name}({args_str})"
                print(
                    f"[STEP] step={step_num} action={action_str} reward={reward:.2f} "
                    f"done={'true' if done else 'false'} error={error if error else 'null'}",
                    flush=True,
                )

                messages.append(
                    {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [
                            {
                                "id": tool_call.id,
                                "type": "function",
                                "function": {"name": fn_name, "arguments": json.dumps(fn_args)},
                            }
                        ],
                    }
                )
                messages.append({"role": "tool", "tool_call_id": tool_call.id, "content": result_text})

                if done:
                    break
            except Exception as exc:
                rewards.append(0.0)
                print(f"[STEP] step={step_num} action=error reward=0.00 done=false error={exc}", flush=True)
                print(f"[DEBUG] exception at step {step_num} for task={task_name} seed={seed}: {exc}", file=sys.stderr, flush=True)
                break

        score = float(getattr(obs.metadata, "grade", 0.0)) if obs is not None else 0.0
        success = score >= SUCCESS_SCORE_THRESHOLD
        rewards_str = ",".join(f"{reward:.2f}" for reward in rewards)
        print(
            f"[END] success={'true' if success else 'false'} steps={len(rewards)} score={score:.2f} rewards={rewards_str}",
            flush=True,
        )
        return TaskRunResult(task=task_name, seed=seed, score=score, steps=len(rewards), success=success)
    finally:
        if hasattr(env, "close"):
            env.close()


def main():
    if not API_KEY:
        print("ERROR: set OPENAI_API_KEY, HF_TOKEN, or API_KEY", file=sys.stderr)
        sys.exit(1)

    print(f"[DEBUG] API_BASE_URL={API_BASE_URL}", file=sys.stderr, flush=True)
    print(f"[DEBUG] MODEL_NAME={MODEL_NAME}", file=sys.stderr, flush=True)
    print(f"[DEBUG] EVAL_SEEDS={','.join(str(seed) for seed in EVAL_SEEDS)}", file=sys.stderr, flush=True)

    client = create_client()
    results: dict[str, list[TaskRunResult]] = {task_cfg["name"]: [] for task_cfg in TASKS}

    for task_cfg in TASKS:
        for seed in EVAL_SEEDS:
            try:
                results[task_cfg["name"]].append(run_task_seed(task_cfg, seed, client))
            except Exception as exc:
                results[task_cfg["name"]].append(
                    TaskRunResult(task=task_cfg["name"], seed=seed, score=0.0, steps=0, success=False)
                )
                print(f"[DEBUG] task={task_cfg['name']} seed={seed} failed: {exc}", file=sys.stderr, flush=True)
                traceback.print_exc(file=sys.stderr)

    print("\n[DEBUG] ===== MULTI-SEED SUMMARY =====", file=sys.stderr)
    for task_name, runs in results.items():
        scores = [run.score for run in runs]
        steps = [run.steps for run in runs]
        print(
            f"[DEBUG] {task_name:8s} | scores={','.join(f'{score:.2f}' for score in scores)} "
            f"| mean={statistics.mean(scores):.2f} std={statistics.pstdev(scores):.2f} "
            f"| mean_steps={statistics.mean(steps):.1f}",
            file=sys.stderr,
        )
    overall_scores = [run.score for runs in results.values() for run in runs]
    print(
        f"[DEBUG] overall mean={statistics.mean(overall_scores):.2f} std={statistics.pstdev(overall_scores):.2f}",
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
