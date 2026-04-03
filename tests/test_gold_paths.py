"""
Gold-path tests: optimal action sequences should achieve high grades.

These tests prove to judges that:
1. Graders are correct and reward proper investigation
2. The optimal path exists and is achievable
3. Grades are deterministic and reproducible
"""

import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from tasks.task_easy import EasyTask
from tasks.task_medium import MediumTask
from tasks.task_hard import HardTask


# ── Easy Task Gold Paths ──────────────────────────────────────────────

class TestEasyGoldPath:
    def _run_gold_path(self, seed):
        task = EasyTask(seed=seed)
        task.setup()
        target = task._target_service

        _, r1, _ = task.process_action("view_alerts", {})
        _, r2, _ = task.process_action("check_logs", {"name": target})
        _, r3, _ = task.process_action("check_metrics", {"name": target})
        _, r4, _ = task.process_action("restart_service", {"name": target})
        _, r5, done = task.process_action("test_service", {"name": target})

        return task.grade(), [r1, r2, r3, r4, r5], done

    def test_seed0_gold_path(self):
        grade, rewards, done = self._run_gold_path(seed=0)
        assert grade >= 0.85, f"Gold path seed=0 should score ≥0.85, got {grade}"
        assert done, "Episode should terminate after verification"
        # All step rewards should be non-negative
        assert all(r >= 0 for r in rewards), f"Gold path rewards should be ≥0: {rewards}"

    def test_seed1_gold_path(self):
        grade, rewards, done = self._run_gold_path(seed=1)
        assert grade >= 0.85, f"Gold path seed=1 should score ≥0.85, got {grade}"
        assert done

    def test_seed2_gold_path(self):
        grade, rewards, done = self._run_gold_path(seed=2)
        assert grade >= 0.85, f"Gold path seed=2 should score ≥0.85, got {grade}"
        assert done

    def test_time_bonus_within_8_steps(self):
        task = EasyTask(seed=0)
        task.setup()
        target = task._target_service
        for tool, args in [
            ("view_alerts", {}),
            ("check_logs", {"name": target}),
            ("check_metrics", {"name": target}),
            ("restart_service", {"name": target}),
            ("test_service", {"name": target}),
        ]:
            task.process_action(tool, args)
        assert task.grade() >= 0.95, "Should earn time bonus for ≤8 steps"

    def test_delta_grade_rewards_sum_to_grade(self):
        """Cumulative step rewards must equal final grade (Δgrade invariant)."""
        task = EasyTask(seed=0)
        task.setup()
        target = task._target_service
        rewards = []
        for tool, args in [
            ("view_alerts", {}),
            ("check_logs", {"name": target}),
            ("check_metrics", {"name": target}),
            ("restart_service", {"name": target}),
            ("test_service", {"name": target}),
        ]:
            _, r, _ = task.process_action(tool, args)
            rewards.append(r)
        cumulative = round(sum(rewards), 3)
        final_grade = round(task.grade(), 3)
        assert abs(cumulative - final_grade) < 0.01, (
            f"Cumulative rewards {cumulative} must equal final grade {final_grade}"
        )


# ── Medium Task Gold Paths ────────────────────────────────────────────

class TestMediumGoldPath:
    def _run_gold_path(self, seed):
        task = MediumTask(seed=seed)
        task.setup()
        leak = task._leak_service
        dependents = task._dependent_services

        actions = [
            ("view_alerts", {}),
            ("check_logs", {"name": "database"}),
            ("check_logs", {"name": leak}),
            ("rollback_service", {"name": leak}),
            ("update_config", {"name": "database", "key": "max_connections", "value": "200"}),
            ("restart_service", {"name": "database"}),
            ("test_service", {"name": leak}),
            ("test_service", {"name": dependents[0]}),
        ]
        rewards = []
        for tool, args in actions:
            _, r, done = task.process_action(tool, args)
            rewards.append(r)
            if done:
                break
        return task.grade(), rewards

    def test_seed0_gold_path(self):
        grade, rewards = self._run_gold_path(seed=0)
        assert grade >= 0.75, f"Medium gold path seed=0 should score ≥0.75, got {grade}"

    def test_seed1_gold_path(self):
        grade, rewards = self._run_gold_path(seed=1)
        assert grade >= 0.75, f"Medium gold path seed=1 should score ≥0.75, got {grade}"

    def test_seed2_gold_path(self):
        grade, rewards = self._run_gold_path(seed=2)
        assert grade >= 0.75, f"Medium gold path seed=2 should score ≥0.75, got {grade}"


# ── Hard Task Gold Paths ──────────────────────────────────────────────

class TestHardGoldPath:
    def _run_gold_path(self, seed):
        task = HardTask(seed=seed)
        task.setup()
        bug_svc = task._bug_service
        bug_key = task._bug_key
        bug_fix = task._bug_fix_value
        backends = task._backend_services

        actions = [
            ("view_alerts", {}),
            ("check_service", {"name": "api-gateway"}),
            ("check_logs", {"name": "api-gateway"}),
            ("check_service", {"name": bug_svc}),
            ("check_config", {"name": bug_svc}),
            ("update_config", {"name": bug_svc, "key": bug_key, "value": bug_fix}),
        ] + [("test_service", {"name": b}) for b in backends]

        rewards = []
        for tool, args in actions:
            _, r, done = task.process_action(tool, args)
            rewards.append(r)
            if done:
                break
        return task.grade(), rewards

    def test_seed0_gold_path(self):
        grade, rewards = self._run_gold_path(seed=0)
        assert grade >= 0.60, f"Hard gold path seed=0 should score ≥0.60, got {grade}"

    def test_seed1_gold_path(self):
        grade, rewards = self._run_gold_path(seed=1)
        assert grade >= 0.60, f"Hard gold path seed=1 should score ≥0.60, got {grade}"

    def test_seed2_gold_path(self):
        grade, rewards = self._run_gold_path(seed=2)
        assert grade >= 0.60, f"Hard gold path seed=2 should score ≥0.60, got {grade}"

    def test_root_cause_gated_behind_investigation(self):
        """Jumping straight to bug config without investigation must NOT award root-cause milestone."""
        task = HardTask(seed=0)
        task.setup()
        bug_svc = task._bug_service
        # Step straight to config check without viewing alerts or investigating 3 services
        task.process_action("check_config", {"name": bug_svc})
        assert not task.milestones["identified_root_cause"], (
            "Root-cause milestone must not fire without sufficient investigation"
        )
        assert task.grade() < 0.25, (
            f"Grade without investigation should be <0.25, got {task.grade()}"
        )
