"""Standalone copy of prototypes/rule-routing-engine/core.py (v0.1)."""
"""Reusable, deterministic category-to-queue routing foundation."""
from dataclasses import dataclass
from typing import Iterable

@dataclass(frozen=True)
class RoutingRule:
    name: str
    queue: str
    categories: frozenset[str]
    priority: int = 100

def choose_queue(category: str, rules: Iterable[RoutingRule], default: str = "general") -> str:
    if not isinstance(category, str):
        raise TypeError("category must be a string")
    label = category.strip().casefold()
    for rule in sorted(rules, key=lambda r: (r.priority, r.name)):
        if label in {item.strip().casefold() for item in rule.categories}:
            return rule.queue
    return default
