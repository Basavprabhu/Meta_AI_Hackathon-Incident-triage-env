"""Adversarial tests that validate penalties and shortcut resistance."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tasks.task_easy import EasyTask
from tasks.task_medium import MediumTask
from tasks.task_hard import HardTask


class TestEasyAdversarial:
    def test_wrong_service_restart_penalty_is_immediate(self):
        task = EasyTask(seed=0)
        task.setup()
        _, reward, _ = task.process_action("restart_service", {"name": "api-gateway"})
        assert reward < 0.0

    def test_skipping_investigation_scores_lower(self):
        task = EasyTask(seed=0)
        task.setup()
        target = task._target_service
        task.process_action("restart_service", {"name": target})
        task.process_action("test_service", {"name": target})
        assert task.grade() < 0.75


class TestMediumAdversarial:
    def test_shortcut_does_not_end_episode(self):
        task = MediumTask(seed=0)
        task.setup()
        leak = task._leak_service
        task.process_action("rollback_service", {"name": leak})
        _, _, done = task.process_action("test_service", {"name": leak})
        assert not done
        assert task.grade() < 0.60

    def test_wrong_rollback_is_penalized(self):
        task = MediumTask(seed=0)
        task.setup()
        _, reward, _ = task.process_action("rollback_service", {"name": "redis-cache"})
        assert reward < 0.0

    def test_restarting_dependents_is_penalized(self):
        task = MediumTask(seed=0)
        task.setup()
        _, reward, _ = task.process_action("restart_service", {"name": task._dependent_services[0]})
        assert reward < 0.0


class TestHardAdversarial:
    def test_root_cause_not_unlocked_without_change_evidence(self):
        task = HardTask(seed=0)
        task.setup()
        task.process_action("view_alerts", {})
        task.process_action("check_service", {"name": "api-gateway"})
        task.process_action("check_logs", {"name": "auth-service"})
        task.process_action("check_metrics", {"name": "payment-service"})
        task.process_action("check_config", {"name": task._bug_service})
        assert not task.milestones["identified_root_cause"]

    def test_unnecessary_restart_penalized(self):
        task = HardTask(seed=0)
        task.setup()
        _, reward, _ = task.process_action("restart_service", {"name": "api-gateway"})
        assert reward < 0.0

    def test_red_herring_fix_penalized(self):
        task = HardTask(seed=0)
        task.setup()
        _, reward, _ = task.process_action(
            "update_config",
            {"name": "auth-service", "key": "ssl_cert_expiry_days", "value": "365"},
        )
        assert reward < 0.0

    def test_all_backends_must_be_verified(self):
        task = HardTask(seed=0)
        task.setup()
        bug_svc = task._bug_service
        bug_key = task._bug_key
        bug_fix = task._bug_fix_value
        for tool, args in [
            ("view_alerts", {}),
            ("view_dashboard", {}),
            ("check_service", {"name": "api-gateway"}),
            ("check_logs", {"name": "auth-service"}),
            ("check_metrics", {"name": "payment-service"}),
            ("view_deploy_history", {"name": bug_svc}),
            ("check_config", {"name": bug_svc}),
            ("update_config", {"name": bug_svc, "key": bug_key, "value": bug_fix}),
        ]:
            task.process_action(tool, args)

        task.process_action("test_service", {"name": "api-gateway"})
        _, _, done = task.process_action("test_service", {"name": "auth-service"})
        assert not done
        task.process_action("test_service", {"name": "user-service"})
        _, _, done = task.process_action("test_service", {"name": "payment-service"})
        assert done
