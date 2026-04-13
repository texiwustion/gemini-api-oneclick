#!/usr/bin/env python3
"""Watch Gemini gateway health and sync Chrome cookies on real auth failures."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.sync_google_cookies import DEFAULT_REMOTE, DEFAULT_REMOTE_ROOT, fetch_remote_slot_health

DEFAULT_STATE_FILE = ROOT / "state" / "cookie_watchdog_state.json"
DEFAULT_GATEWAY_URL = "http://1.95.80.155:21116"
GOOD_TIERS = {"pro", "plus", "ultra"}


def fetch_json(url: str, *, headers: dict[str, str] | None = None, timeout: int = 15) -> dict:
    request = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def find_container(gateway_status: dict, account: int) -> dict:
    for container in gateway_status.get("containers", []):
        if int(container.get("num", -1)) == account:
            return container
    raise KeyError(f"Account {account} not found in gateway status")


def evaluate_account_health(slot_health: dict, container: dict) -> tuple[bool, list[str]]:
    reasons: list[str] = []

    auth_status = slot_health.get("auth_status")
    slot_tier = str(slot_health.get("tier", {}).get("label", "")).lower()
    if auth_status != "AVAILABLE":
        reasons.append(f"slot auth_status={auth_status}")
    if slot_tier not in GOOD_TIERS:
        reasons.append(f"slot tier={slot_tier or 'unknown'}")

    if not bool(container.get("enabled", True)):
        reasons.append("container enabled=false")
    if not bool(container.get("healthy", False)):
        reasons.append("container unhealthy")
    if bool(container.get("needs_cookie")):
        reasons.append("container needs_cookie=true")
    if bool(container.get("img_blocked")):
        reasons.append("container img_blocked=true")

    container_tier = str(container.get("tier", "")).lower()
    if container_tier and container_tier not in GOOD_TIERS:
        reasons.append(f"container tier={container_tier}")

    last_error_type = slot_health.get("last_error_type")
    if last_error_type in {"cookie_expired", "image_blocked"}:
        reasons.append(f"slot last_error_type={last_error_type}")

    return len(reasons) == 0, reasons


def load_state(path: Path) -> dict:
    if not path.exists():
        return {
            "consecutive_failures": 0,
            "cooldown_until": 0,
            "last_reason": "",
            "last_checked_at": 0,
            "last_sync_at": 0,
            "last_sync_ok": True,
        }
    return json.loads(path.read_text(encoding="utf-8"))


def save_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def update_watchdog_state(
    state: dict,
    *,
    healthy: bool,
    now: int,
    threshold: int,
    cooldown_seconds: int,
) -> tuple[bool, dict]:
    updated = dict(state)
    updated["last_checked_at"] = now

    if healthy:
        updated["consecutive_failures"] = 0
        updated["last_reason"] = ""
        return False, updated

    if now < int(updated.get("cooldown_until", 0) or 0):
        updated["consecutive_failures"] = 0
        return False, updated

    failures = int(updated.get("consecutive_failures", 0) or 0) + 1
    updated["consecutive_failures"] = failures
    if failures < threshold:
        return False, updated

    updated["consecutive_failures"] = 0
    updated["cooldown_until"] = now + cooldown_seconds
    return True, updated


def run_sync(args: argparse.Namespace) -> tuple[bool, str]:
    cmd = [
        sys.executable,
        str(ROOT / "scripts" / "sync_google_cookies.py"),
        "--account",
        str(args.account),
        "--account-index",
        str(args.account_index),
        "--remote",
        args.remote,
        "--remote-root",
        args.remote_root,
        "--timeout",
        str(args.sync_timeout),
    ]
    env = os.environ.copy()
    env["SYNC_SUDO_PASSWORD"] = args.sudo_password
    proc = subprocess.run(cmd, text=True, capture_output=True, env=env)
    output = (proc.stdout + proc.stderr).strip()
    return proc.returncode == 0, output


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Watch gateway health and auto-sync Chrome cookies on auth failures.")
    parser.add_argument("--gateway-url", default=os.getenv("WATCHDOG_GATEWAY_URL", DEFAULT_GATEWAY_URL))
    parser.add_argument("--panel-token", default=os.getenv("WATCHDOG_PANEL_TOKEN", ""))
    parser.add_argument("--remote", default=os.getenv("SYNC_REMOTE", DEFAULT_REMOTE))
    parser.add_argument("--remote-root", default=os.getenv("SYNC_REMOTE_ROOT", DEFAULT_REMOTE_ROOT))
    parser.add_argument("--account", type=int, default=int(os.getenv("WATCHDOG_ACCOUNT", "1")))
    parser.add_argument("--account-index", type=int, default=int(os.getenv("WATCHDOG_ACCOUNT_INDEX", "2")))
    parser.add_argument("--state-file", default=os.getenv("WATCHDOG_STATE_FILE", str(DEFAULT_STATE_FILE)))
    parser.add_argument("--failure-threshold", type=int, default=int(os.getenv("WATCHDOG_FAILURE_THRESHOLD", "2")))
    parser.add_argument("--cooldown-seconds", type=int, default=int(os.getenv("WATCHDOG_COOLDOWN_SECONDS", "2700")))
    parser.add_argument("--sync-timeout", type=int, default=int(os.getenv("WATCHDOG_SYNC_TIMEOUT", "180")))
    parser.add_argument("--sudo-password", default=os.getenv("SYNC_SUDO_PASSWORD", ""))
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not args.panel_token:
        raise SystemExit("Missing panel token. Set WATCHDOG_PANEL_TOKEN.")
    if not args.sudo_password:
        raise SystemExit("Missing sudo password. Set SYNC_SUDO_PASSWORD.")

    state_path = Path(args.state_file)
    state = load_state(state_path)
    now = int(time.time())

    try:
        gateway_status = fetch_json(
            f"{args.gateway_url.rstrip('/')}/gateway/status",
            headers={"Authorization": f"Bearer {args.panel_token}"},
        )
        slot_health = fetch_remote_slot_health(args.remote, args.account)
        container = find_container(gateway_status, args.account)
        healthy, reasons = evaluate_account_health(slot_health, container)
    except (urllib.error.URLError, KeyError, json.JSONDecodeError) as exc:
        healthy = False
        reasons = [f"watchdog probe failed: {exc}"]

    state["last_reason"] = "; ".join(reasons)
    should_trigger, state = update_watchdog_state(
        state,
        healthy=healthy,
        now=now,
        threshold=args.failure_threshold,
        cooldown_seconds=args.cooldown_seconds,
    )

    if healthy:
        save_state(state_path, state)
        print("[watchdog] healthy")
        return 0

    if not should_trigger:
        save_state(state_path, state)
        print(f"[watchdog] anomaly noted: {state['last_reason']}")
        return 0

    print(f"[watchdog] trigger sync: {state['last_reason']}")
    ok, output = run_sync(args)
    state["last_sync_at"] = now
    state["last_sync_ok"] = ok
    if output:
        state["last_sync_output"] = output[-4000:]
    if not ok:
        save_state(state_path, state)
        print(output)
        return 1

    save_state(state_path, state)
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
