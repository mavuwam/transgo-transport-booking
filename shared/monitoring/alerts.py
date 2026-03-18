"""Alert rules engine with configurable thresholds.

Provides alert rule definitions, evaluation, and notification
dispatching for service downtime, error rates, and compliance violations.
"""

import time
import threading
from enum import Enum
from typing import Any, Callable, Dict, List, Optional
from dataclasses import dataclass, field


class AlertSeverity(str, Enum):
    """Alert severity levels."""
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class AlertState(str, Enum):
    """Current state of an alert."""
    OK = "ok"
    FIRING = "firing"
    RESOLVED = "resolved"


@dataclass
class AlertRule:
    """A configurable alert rule.

    Attributes:
        name: Unique rule name.
        description: Human-readable description.
        severity: Alert severity level.
        condition: Callable that returns True when alert should fire.
        cooldown_seconds: Minimum time between repeated firings.
        labels: Additional metadata labels.
    """
    name: str
    description: str
    severity: AlertSeverity
    condition: Callable[[], bool]
    cooldown_seconds: float = 300.0
    labels: Dict[str, str] = field(default_factory=dict)


@dataclass
class Alert:
    """A fired alert instance."""
    rule_name: str
    severity: AlertSeverity
    description: str
    state: AlertState
    fired_at: float
    resolved_at: Optional[float] = None
    labels: Dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "rule_name": self.rule_name,
            "severity": self.severity.value,
            "description": self.description,
            "state": self.state.value,
            "fired_at": self.fired_at,
            "resolved_at": self.resolved_at,
            "labels": self.labels,
        }


class AlertManager:
    """Manages alert rules, evaluation, and notification dispatch.

    Evaluates registered rules and fires/resolves alerts based on
    configurable conditions and cooldown periods.
    """

    def __init__(self, service_name: str):
        self.service_name = service_name
        self._rules: Dict[str, AlertRule] = {}
        self._active_alerts: Dict[str, Alert] = {}
        self._alert_history: List[Alert] = []
        self._last_fired: Dict[str, float] = {}
        self._handlers: List[Callable[[Alert], None]] = []
        self._lock = threading.Lock()

    def register_rule(self, rule: AlertRule) -> None:
        """Register an alert rule."""
        with self._lock:
            self._rules[rule.name] = rule

    def remove_rule(self, name: str) -> None:
        """Remove an alert rule."""
        with self._lock:
            self._rules.pop(name, None)

    def add_handler(self, handler: Callable[[Alert], None]) -> None:
        """Add a notification handler called when alerts fire or resolve."""
        self._handlers.append(handler)

    def evaluate(self) -> List[Alert]:
        """Evaluate all rules and return newly fired/resolved alerts."""
        new_alerts: List[Alert] = []
        now = time.time()

        with self._lock:
            for name, rule in self._rules.items():
                try:
                    condition_met = rule.condition()
                except Exception:
                    # If condition evaluation fails, treat as firing
                    condition_met = True

                if condition_met:
                    # Check cooldown
                    last = self._last_fired.get(name, 0)
                    if name not in self._active_alerts and (now - last) >= rule.cooldown_seconds:
                        alert = Alert(
                            rule_name=name,
                            severity=rule.severity,
                            description=rule.description,
                            state=AlertState.FIRING,
                            fired_at=now,
                            labels={**rule.labels, "service": self.service_name},
                        )
                        self._active_alerts[name] = alert
                        self._alert_history.append(alert)
                        self._last_fired[name] = now
                        new_alerts.append(alert)
                else:
                    # Resolve if previously firing
                    if name in self._active_alerts:
                        alert = self._active_alerts.pop(name)
                        alert.state = AlertState.RESOLVED
                        alert.resolved_at = now
                        new_alerts.append(alert)

        # Notify handlers outside the lock
        for alert in new_alerts:
            for handler in self._handlers:
                try:
                    handler(alert)
                except Exception:
                    pass

        return new_alerts

    def get_active_alerts(self) -> List[Alert]:
        """Get all currently firing alerts."""
        with self._lock:
            return list(self._active_alerts.values())

    def get_alert_history(self) -> List[Alert]:
        """Get full alert history."""
        with self._lock:
            return list(self._alert_history)

    def is_firing(self, rule_name: str) -> bool:
        """Check if a specific rule is currently firing."""
        with self._lock:
            return rule_name in self._active_alerts

    def clear(self) -> None:
        """Clear all alerts and history (for testing)."""
        with self._lock:
            self._active_alerts.clear()
            self._alert_history.clear()
            self._last_fired.clear()


def create_error_rate_rule(
    name: str,
    error_counter: Any,
    total_counter: Any,
    threshold: float = 0.1,
    severity: AlertSeverity = AlertSeverity.CRITICAL,
    labels: Optional[Dict[str, str]] = None,
) -> AlertRule:
    """Create an alert rule for high error rates.

    Args:
        name: Rule name.
        error_counter: Counter tracking errors.
        total_counter: Counter tracking total requests.
        threshold: Error rate threshold (0.0 to 1.0).
        severity: Alert severity.
        labels: Additional labels.
    """
    def check_error_rate() -> bool:
        total = total_counter.get()
        if total == 0:
            return False
        return error_counter.get() / total > threshold

    return AlertRule(
        name=name,
        description=f"Error rate exceeds {threshold * 100}%",
        severity=severity,
        condition=check_error_rate,
        labels=labels or {},
    )


def create_service_health_rule(
    name: str,
    health_gauge: Any,
    severity: AlertSeverity = AlertSeverity.CRITICAL,
    labels: Optional[Dict[str, str]] = None,
) -> AlertRule:
    """Create an alert rule for service downtime.

    Args:
        name: Rule name.
        health_gauge: Gauge where 1=healthy, 0=unhealthy.
        severity: Alert severity.
        labels: Additional labels.
    """
    def check_health() -> bool:
        return health_gauge.get() == 0

    return AlertRule(
        name=name,
        description=f"Service {name} is down",
        severity=severity,
        condition=check_health,
        labels=labels or {},
    )


def create_compliance_violation_rule(
    name: str,
    violation_counter: Any,
    threshold: int = 0,
    severity: AlertSeverity = AlertSeverity.CRITICAL,
    labels: Optional[Dict[str, str]] = None,
) -> AlertRule:
    """Create an alert rule for compliance violations.

    Args:
        name: Rule name.
        violation_counter: Counter tracking violations.
        threshold: Number of violations to trigger alert.
        severity: Alert severity.
        labels: Additional labels.
    """
    def check_violations() -> bool:
        return violation_counter.get() > threshold

    return AlertRule(
        name=name,
        description=f"Compliance violations exceed {threshold}",
        severity=severity,
        condition=check_violations,
        labels=labels or {},
    )
