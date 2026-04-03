# Balanced Upgrade Plan for the Incident Triage Submission

## Summary

Current verdict: the concept is strong and hackathon-relevant, but the submission is not yet “win-quality” and may not be submission-safe as-is. The biggest risks are not the idea itself; they are compliance and evaluator alignment.

The highest-priority problems to fix are:
- The baseline script does not appear to follow the required stdout contract exactly and likely risks evaluator parsing failure.
- Step rewards, penalties, and final grades are not aligned, which weakens the reward story and may break reproducibility.
- The medium and hard tasks can be completed through shortcuts that bypass the intended difficulty and make the grader look shallow.
- The environment presents mostly generic MCP metadata rather than a strong typed domain model, which weakens the “clean OpenEnv environment” story for judges.

## Key Changes

### 1. Make the submission safe to submit
- Rewrite `inference.py` so stdout contains only the required `[START]`, `[STEP]`, and `[END]` lines, in the exact expected field order, and include a final normalized `score`.
- Remove extra separator/summary prints from stdout and push any optional debugging to stderr only.
- Make baseline execution deterministic: use fixed temperature/seed settings, fixed task order, fixed max-steps, and explicit score normalization.
- Ensure the script accepts the exact required environment variables and fails fast with a clear error if they are missing.

### 2. Fix reward and grader integrity
- Make per-step reward equal the actual incremental change in the final score, including negative rewards for bad actions.
- Stop storing important penalties only in final grading; apply them immediately on the step where the bad action occurs.
- Define a single score contract for each task: max achievable score, normalization to `[0.0, 1.0]`, and consistent handling of time bonuses and penalties.
- Expose a concise score breakdown in `info`/metadata for debugging and tests, but do not leak hidden grader logic to the agent prompt.

### 3. Repair task difficulty progression
- Medium task should not end after verifying only `payment-service`; require full incident recovery, including DB recovery and at least one dependent service recovery.
- Hard task should not award root-cause identification just for inspecting LB config once; require broader investigation evidence before the root-cause milestone unlocks.
- Hard task should require a more convincing finish condition than “fix config + verify any 2 services”; require recovery of the full affected path or a stricter subset tied to the incident.
- Add at least one anti-solution path per task that proves wrong-but-plausible actions score materially lower than the gold path.

### 4. Raise judge appeal
- Upgrade the environment from “tool outputs in metadata” to a clearer typed task model: structured alerts, service snapshots, incident status, and action/result schemas.
- Add seeded scenario variation inside each difficulty level so the environment tests reasoning instead of memorization.
- Increase realism by making symptoms evolve causally across steps, not just flip from unhealthy to healthy after one correct action.
- Clean up unrealistic or stale scenario details so the world feels production-grade and internally consistent.

## Public Interfaces / Types

- Introduce explicit task-facing models for observation payloads and action arguments, even if the transport remains MCP-based.
- Standardize metadata fields across tasks: `task`, `step`, `score`, `score_breakdown`, `incident_status`, and `result`.
- Make `reset()` consistently accept `task_name` and optional `seed`, and ensure `state()` exposes structured incident state rather than only a generic counter.
- Keep the tool surface stable, but document exact arguments, failure modes, and which actions can change world state.

## Test Plan

- Run clean-machine validation: `docker build`, `openenv validate`, server boot, `/reset`, and one end-to-end `step`.
- Add gold-path tests for all 3 tasks with expected score ranges near the documented baseline.
- Add adversarial tests for each task: wrong restart, wrong rollback, red-herring fix, premature verification, and repeated actions.
- Run the baseline script multiple times with the same model/settings and confirm reproducible scores and exact stdout formatting.
- Verify the HF Space responds with HTTP 200 on `/reset` and that the deployed behavior matches local Docker behavior.

## Assumptions and Defaults

- I’m optimizing for the “Balanced” path: fix all submission-risk issues first, then add one strong win-factor improvement instead of doing a full rewrite.
- I could not independently verify `docker build`, `openenv validate`, or the current HF Space behavior from this workspace because `docker` is unavailable here and the checked-in `.venv` entry points are broken on this machine.
- If time is limited, the best win-per-hour sequence is: inference contract, reward/grader alignment, medium/hard task boundary fixes, then seeded task variation.
- If you want the highest chance of standing out, the single best non-trivial upgrade is turning the hard task into a genuinely investigative scenario with gated evidence and seeded variants.
