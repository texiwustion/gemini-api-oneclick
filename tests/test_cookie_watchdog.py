import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.cookie_watchdog import evaluate_account_health, update_watchdog_state


class CookieWatchdogTests(unittest.TestCase):
    def test_busy_container_with_available_pro_account_is_healthy(self) -> None:
        slot_health = {
            "auth_status": "AVAILABLE",
            "tier": {"label": "pro"},
            "last_error_type": "",
        }
        container = {
            "healthy": True,
            "enabled": True,
            "busy": True,
            "needs_cookie": False,
            "img_blocked": False,
            "tier": "pro",
            "last_error": "",
        }

        healthy, reasons = evaluate_account_health(slot_health, container)

        self.assertTrue(healthy)
        self.assertEqual(reasons, [])

    def test_detects_auth_and_cookie_related_failure_signals(self) -> None:
        slot_health = {
            "auth_status": "UNAUTHENTICATED",
            "tier": {"label": "free"},
            "last_error_type": "cookie_expired",
        }
        container = {
            "healthy": False,
            "enabled": True,
            "busy": False,
            "needs_cookie": True,
            "img_blocked": True,
            "tier": "free",
            "last_error": "cookie expired",
        }

        healthy, reasons = evaluate_account_health(slot_health, container)

        self.assertFalse(healthy)
        self.assertIn("slot auth_status=UNAUTHENTICATED", reasons)
        self.assertIn("slot tier=free", reasons)
        self.assertIn("container unhealthy", reasons)
        self.assertIn("container needs_cookie=true", reasons)
        self.assertIn("container img_blocked=true", reasons)

    def test_triggers_only_after_threshold_and_respects_cooldown(self) -> None:
        state = {"consecutive_failures": 0, "cooldown_until": 0}

        should_trigger, state = update_watchdog_state(
            state,
            healthy=False,
            now=100,
            threshold=2,
            cooldown_seconds=2700,
        )
        self.assertFalse(should_trigger)
        self.assertEqual(state["consecutive_failures"], 1)

        should_trigger, state = update_watchdog_state(
            state,
            healthy=False,
            now=200,
            threshold=2,
            cooldown_seconds=2700,
        )
        self.assertTrue(should_trigger)
        self.assertEqual(state["consecutive_failures"], 0)
        self.assertEqual(state["cooldown_until"], 2900)

        should_trigger, state = update_watchdog_state(
            state,
            healthy=False,
            now=300,
            threshold=2,
            cooldown_seconds=2700,
        )
        self.assertFalse(should_trigger)
        self.assertEqual(state["consecutive_failures"], 0)


if __name__ == "__main__":
    unittest.main()
