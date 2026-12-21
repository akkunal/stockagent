"""Shared result types for rule modules."""
from dataclasses import dataclass, field

PASS, FAIL, MANUAL, INFO = "PASS", "FAIL", "MANUAL", "INFO"


@dataclass
class Check:
    label: str
    status: str
    detail: str = ""


@dataclass
class RuleResult:
    name: str
    checks: list = field(default_factory=list)
    blockers: list = field(default_factory=list)   # hard reasons not to buy now
    extra: dict = field(default_factory=dict)

    def add(self, label, status, detail=""):
        if type(status).__name__ in ("bool", "bool_"):
            status = PASS if status else FAIL
        self.checks.append(Check(label, status, detail))

    def block(self, reason):
        self.blockers.append(reason)

    @property
    def score(self):
        """Percent of scored checks passed, or None if nothing could be scored."""
        p = sum(c.status == PASS for c in self.checks)
        f = sum(c.status == FAIL for c in self.checks)
        return None if p + f == 0 else 100.0 * p / (p + f)
