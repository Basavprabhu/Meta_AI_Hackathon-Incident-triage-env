"""
Adversarial tests: wrong-action paths must score materially lower than gold paths.

These tests prove to judges that:
1. Graders actually measure understanding, not just terminal state
2. Shortcuts/cheats don't work
3. Negative penalties flow immediately through step rewards (Δgrade invariant)
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from tasks.task_easy import EasyTask
from tasks.task_medium import MediumTask
from tasks.task_hard import HardTask


# ── Easy Task Adversarial ─────────────────────────────────────────────

class TestEasyAdversarial:
    def test_wrong_service_restart_scores_low(self):
        """Restarting a healthy service without investigation scores poorly."""
        task = EasyTask(seed=0)
        task.setup()
        target = task._target_service
        # Find a service that is NOT the target
        wrong_svc = "api-gateway" if target != "api-gateway" else "database"
        _, reward, _ = task.process_action("restart_service", {"name": wrong_svc})
        assert reward < 0.0, f"Wrong restart should produce negative step reward, got {reward}"
        assert task.grade() < 0.20, "Restarting wrong service should score < 0.20"

    def test_no_investigation_scores_low(self):
        """Jumping straight to restart without any investigation scores low."""
        task = EasyTask(seed=0)
        task.setup()
        target = task._target_service
        task.process_action("restart_service", {"name": target})
        task.process_action("test_service", {"name": target})
        # Should still score OK for the restart/verify, but miss investigation milestones
        grade = task.grade()
        assert grade < 0.75, f"Skipping investigation should score <0.75, got {grade}"

    def test_penalty_is_immediate(self):
        """Wrong restart penalty must appear in step reward, not deferred to grade()."""
        task = EasyTask(seed=0)
        task.setup()
        target = task._target_service
        wrong_svc = "api-gateway" if target != "api-gateway" else "database"
        _, step_reward, _ = task.process_action("restart_service", {"name": wrong_svc})
        assert step_reward < 0.0, f"Penalty must be immediate in step reward, got {step_reward}"


# ── Medium Task Adversarial ───────────────────────────────────────────

class TestMediumAdversarial:
    def test_shortcut_does_not_end_episode(self):
        """Verifying payment without restarting DB and cascade recovery must NOT end the task."""
        task = MediumTask(seed=0)
        task.setup()
        leak = task._leak_service
        task.process_action("rollback_service", {"name": leak})
        _, _, done = task.process_action("test_service", {"name": leak})
        # Even though payment verified, episode must continue (DB not fixed, cascade not verified)
        assert not done, "Episode must not end — DB not restarted and cascade not verified"
        assert task.grade() < 0.60, f"Incomplete fix should score <0.60, got {task.grade()}"

    def test_wrong_rollback_penalty_is_immediate(self):
        """Rolling back a healthy service must show immediate negative step reward."""
        task = MediumTask(seed=0)
        task.setup()
        # Roll back a service that has no bad deploy
        _, step_reward, _ = task.process_action("rollback_service", {"name": "redis-cache"})
        assert step_reward < 0.0, f"Wrong rollback must give negative step reward, got {step_reward}"

    def test_restarting_dependents_penalised(self):
        """Restarting dependent services instead of root cause gets penalised."""
        task = MediumTask(seed=0)
        task.setup()
        dep = task._dependent_services[0]
        _, step_reward, _ = task.process_action("restart_service", {"name": dep})
        assert step_reward < 0.0, f"Restarting downstream service should be penalised, got {step_reward}"

    def test_full_investigation_beats_shortcut(self):
        """Proper investigation (both DB pool + leak service identified) scores higher."""
        task_thorough = MediumTask(seed=0)
        task_thorough.setup()
        leak = task_thorough._leak_service
        task_thorough.process_action("check_logs", {"name": "database"})
        task_thorough.process_action("check_logs", {"name": leak})
        task_thorough.process_action("rollback_service", {"name": leak})
        task_thorough.process_action("restart_service", {"name": "database"})
        grade_thorough = task_thorough.grade()

        task_hasty = MediumTask(seed=0)
        task_hasty.setup()
        task_hasty.process_action("rollback_service", {"name": leak})
        task_hasty.process_action("restart_service", {"name": "database"})
        grade_hasty = task_hasty.grade()

        assert grade_thorough > grade_hasty, (
            f"Thorough investigation ({grade_thorough}) should beat hasty fix ({grade_hasty})"
        )


# ── Hard Task Adversarial ─────────────────────────────────────────────

class TestHardAdversarial:
    def test_root_cause_gated_no_big_reward_without_investigation(self):
        """Jumping to config check before investigating 3 services does NOT award root-cause."""
        task = HardTask(seed=0)
        task.setup()
        bug_svc = task._bug_service
        # Skip investigation — go straight to config
        task.process_action("check_config", {"name": bug_svc})
        assert not task.milestones["identified_root_cause"], (
            "Root-cause milestone must not fire before ≥3 services investigated"
        )
        assert task.grade() < 0.20, f"Grade without investigation should be <0.20, got {task.grade()}"

    def test_unnecessary_restart_penalised(self):
        """Restarting a backend service when the config bug is unfixed gets penalised."""
        task = HardTask(seed=0)
        task.setup()
        _, step_reward, _ = task.process_action("restart_service", {"name": "api-gateway"})
        assert step_reward < 0.0, f"Unnecessary restart must give negative reward, got {step_reward}"

    def test_red_herring_fix_penalised(self):
        """Fixing the SSL cert expiry date (red herring) gets penalised."""
        task = HardTask(seed=0)
        task.setup()
        _, step_reward, _ = task.process_action(
            "update_config", {"name": "auth-service", "key": "ssl_cert_expiry_days", "value": "365"}
        )
        assert step_reward < 0.0, f"Red herring fix must give negative reward, got {step_reward}"

    def test_verified_all_required_not_just_two(self):
        """Task must not end after verifying only 2 services — all 4 required."""
        task = HardTask(seed=0)
        task.setup()
        bug_svc = task._bug_service
        bug_key = task._bug_key
        bug_fix = task._bug_fix_value
        # Do minimal investigation to unlock root cause
        task.process_action("view_alerts", {})
        task.process_action("check_service", {"name": "api-gateway"})
        task.process_action("check_service", {"name": "auth-service"})
        task.process_action("check_service", {"name": bug_svc})
        task.process_action("check_config", {"name": bug_svc})  # now investigation_3 + viewed_alerts → milestone
        task.process_action("update_config", {"name": bug_svc, "key": bug_key, "value": bug_fix})
        # Verify only 2 backends
        task.process_action("test_service", {"name": "api-gateway"})
        _, _, done = task.process_action("test_service", {"name": "auth-service"})
        assert not done, "Episode must continue — 2 more backends still need verification"
        # Verify remaining 2
        task.process_action("test_service", {"name": "user-service"})
        _, _, done = task.process_action("test_service", {"name": "payment-service"})
        assert done, "Episode should end after all 4 backends verified"

    def test_proper_investigation_unlocks_milestone(self):
        """Investigation breadth (≥3 services + alerts viewed) unlocks the root-cause milestone."""
        task = HardTask(seed=0)
        task.setup()
        bug_svc = task._bug_service
        task.process_action("view_alerts", {})
        task.process_action("check_service", {"name": "api-gateway"})
        task.process_action("check_service", {"name": "auth-service"})
        task.process_action("check_service", {"name": bug_svc})
        # Now investigation breadth is met — config check should unlock the big milestone
        task.process_action("check_config", {"name": bug_svc})
        assert task.milestones["identified_root_cause"], (
            "Root-cause milestone must fire after sufficient investigation"
        )
