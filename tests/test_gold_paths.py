"""Gold-path tests for the incident triage environment."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tasks.task_easy import EasyTask
from tasks.task_medium import MediumTask
from tasks.task_hard import HardTask


class TestEasyGoldPath:
    def _run_gold_path(self, seed: int):
        task = EasyTask(seed=seed)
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
            _, reward, done = task.process_action(tool, args)
            rewards.append(reward)
            if done:
                break
        return task.grade(), rewards

    def test_easy_seed0(self):
        grade, _ = self._run_gold_path(seed=0)
        assert grade >= 0.85

    def test_easy_seed1(self):
        grade, _ = self._run_gold_path(seed=1)
        assert grade >= 0.85

    def test_easy_seed2(self):
        grade, _ = self._run_gold_path(seed=2)
        assert grade >= 0.85

    def test_easy_delta_grade_matches_final_grade(self):
        grade, rewards = self._run_gold_path(seed=0)
        assert abs(round(sum(rewards), 3) - round(grade, 3)) < 0.01


class TestMediumGoldPath:
    def _run_gold_path(self, seed: int):
        task = MediumTask(seed=seed)
        task.setup()
        leak = task._leak_service
        dependent = task._dependent_services[0]
        for tool, args in [
            ("view_alerts", {}),
            ("check_logs", {"name": "database"}),
            ("check_logs", {"name": leak}),
            ("rollback_service", {"name": leak}),
            ("update_config", {"name": "database", "key": "max_connections", "value": "200"}),
            ("restart_service", {"name": "database"}),
            ("test_service", {"name": leak}),
            ("test_service", {"name": dependent}),
        ]:
            _, _, done = task.process_action(tool, args)
            if done:
                break
        return task.grade()

    def test_medium_seed0(self):
        assert self._run_gold_path(seed=0) >= 0.75

    def test_medium_seed1(self):
        assert self._run_gold_path(seed=1) >= 0.75

    def test_medium_seed2(self):
        assert self._run_gold_path(seed=2) >= 0.75


class TestHardGoldPath:
    def _run_gold_path(self, seed: int):
        task = HardTask(seed=seed)
        task.setup()
        bug_svc = task._bug_service
        bug_key = task._bug_key
        bug_fix = task._bug_fix_value
        actions = [
            ("view_alerts", {}),
            ("view_dashboard", {}),
            ("check_service", {"name": "api-gateway"}),
            ("check_logs", {"name": "auth-service"}),
            ("check_metrics", {"name": "payment-service"}),
            ("view_deploy_history", {"name": bug_svc}),
            ("check_config", {"name": bug_svc}),
            ("update_config", {"name": bug_svc, "key": bug_key, "value": bug_fix}),
            ("update_ticket", {"status": "monitoring", "note": "Mitigated config drift and validating recovery."}),
            ("test_service", {"name": "api-gateway"}),
            ("test_service", {"name": "auth-service"}),
            ("test_service", {"name": "user-service"}),
            ("test_service", {"name": "payment-service"}),
        ]
        for tool, args in actions:
            _, _, done = task.process_action(tool, args)
            if done:
                break
        return task

    def test_hard_seed0(self):
        assert self._run_gold_path(seed=0).grade() >= 0.80

    def test_hard_seed1(self):
        assert self._run_gold_path(seed=1).grade() >= 0.80

    def test_hard_seed2(self):
        assert self._run_gold_path(seed=2).grade() >= 0.80

    def test_hard_root_cause_requires_context(self):
        task = HardTask(seed=0)
        task.setup()
        task.process_action("view_alerts", {})
        task.process_action("check_service", {"name": "api-gateway"})
        task.process_action("check_logs", {"name": "auth-service"})
        task.process_action("check_metrics", {"name": "payment-service"})
        task.process_action("check_config", {"name": task._bug_service})
        assert not task.milestones["identified_root_cause"]
        assert task.grade() < 0.40
