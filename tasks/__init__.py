"""Task registry — exports all task classes."""

from tasks.task_easy import EasyTask
from tasks.task_medium import MediumTask
from tasks.task_hard import HardTask

TASK_REGISTRY = {
    "easy": EasyTask,
    "medium": MediumTask,
    "hard": HardTask,
}

__all__ = ["TASK_REGISTRY", "EasyTask", "MediumTask", "HardTask"]
