from core import RoutingRule, choose_queue

rules = [
    RoutingRule("billing", "finance", frozenset({"invoice", "payment"}), 10),
    RoutingRule("technical", "technical-support", frozenset({"outage", "bug"}), 20),
]
for category in ["invoice", "bug", "general inquiry"]:
    print(f"{category}: {choose_queue(category, rules)}")
