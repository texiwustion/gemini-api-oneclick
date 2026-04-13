#!/usr/bin/env python3
"""Sync current Chrome Google cookies into account env files and remote runtime."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_LOCAL_ENVS = ROOT / "envs"
DEFAULT_REMOTE = "texi@1.95.80.155"
DEFAULT_REMOTE_ROOT = "/home/texi/migrated-src/gemini-api-oneclick"
DEFAULT_WORKER_CONTAINER = "gemini_worker"
DEFAULT_GATEWAY_CONTAINER = "gemini_gateway"


def render_account_env(existing_text: str, *, psid: str, psidts: str, account_index: int) -> str:
    api_key = ""
    for raw_line in existing_text.splitlines():
        line = raw_line.strip()
        if line.startswith("API_KEY="):
            api_key = line.split("=", 1)[1]
            break
    return (
        f"API_KEY={api_key}\n"
        f"ACCOUNT_INDEX={account_index}\n"
        f"SECURE_1PSID={psid}\n"
        f"SECURE_1PSIDTS={psidts}\n"
    )


def load_google_cookies() -> tuple[str, str]:
    try:
        import browser_cookie3  # type: ignore
    except ImportError as exc:
        raise SystemExit(
            "Missing dependency: browser-cookie3. Install it with "
            "`python3 -m pip install --user browser-cookie3`."
        ) from exc

    psid = ""
    psidts = ""
    jar = browser_cookie3.chrome(domain_name=".google.com")
    for cookie in jar:
        if cookie.name == "__Secure-1PSID":
            psid = cookie.value
        elif cookie.name == "__Secure-1PSIDTS":
            psidts = cookie.value
    if not psid or not psidts:
        raise SystemExit("Chrome Google cookies not found: need __Secure-1PSID and __Secure-1PSIDTS.")
    return psid, psidts


def write_local_env(env_path: Path, *, psid: str, psidts: str, account_index: int) -> str:
    existing = env_path.read_text(encoding="utf-8") if env_path.exists() else ""
    rendered = render_account_env(existing, psid=psid, psidts=psidts, account_index=account_index)
    env_path.parent.mkdir(parents=True, exist_ok=True)
    env_path.write_text(rendered, encoding="utf-8")
    return rendered


def run(cmd: list[str], *, input_text: str | None = None, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        input=input_text,
        text=True,
        check=check,
        capture_output=True,
    )


def ssh(remote: str, command: str, *, input_text: str | None = None) -> str:
    proc = run(
        ["ssh", "-o", "StrictHostKeyChecking=no", remote, command],
        input_text=input_text,
    )
    return proc.stdout


def build_remote_write_command(remote_env_path: str, rendered_env: str) -> str:
    quoted_path = json.dumps(remote_env_path)
    quoted_content = json.dumps(rendered_env)
    return (
        "python3 - <<'PY'\n"
        "from pathlib import Path\n"
        f"path = Path({quoted_path})\n"
        f"content = {quoted_content}\n"
        "path.parent.mkdir(parents=True, exist_ok=True)\n"
        "path.write_text(content, encoding='utf-8')\n"
        "print(path.read_text(encoding='utf-8'))\n"
        "PY"
    )


def write_remote_env(
    remote: str,
    remote_env_path: str,
    *,
    rendered_env: str,
) -> None:
    ssh(remote, build_remote_write_command(remote_env_path, rendered_env))


def restart_remote(remote: str, sudo_password: str, worker_name: str, gateway_name: str) -> None:
    command = f"sudo -S docker restart {worker_name} {gateway_name}"
    ssh(remote, command, input_text=sudo_password + "\n")


def fetch_remote_slot_health(remote: str, account: int) -> dict:
    out = ssh(remote, f"curl -sS http://127.0.0.1:7860/slot/{account}/health")
    return json.loads(out)


def fetch_remote_gateway_health(remote: str) -> dict:
    out = ssh(remote, "curl -sS http://127.0.0.1:21116/health")
    return json.loads(out)


def wait_for_remote_ready(remote: str, account: int, timeout: int) -> tuple[dict, dict]:
    deadline = time.time() + timeout
    last_slot: dict = {}
    last_gateway: dict = {}
    while time.time() < deadline:
        try:
            last_slot = fetch_remote_slot_health(remote, account)
        except Exception:
            last_slot = {}
        try:
            last_gateway = fetch_remote_gateway_health(remote)
        except Exception:
            last_gateway = {}

        if (
            last_slot.get("auth_status") == "AVAILABLE"
            and last_slot.get("tier", {}).get("label") in {"pro", "plus", "ultra"}
            and last_gateway.get("available", 0) >= 1
        ):
            return last_slot, last_gateway
        time.sleep(5)
    raise SystemExit(
        "Remote did not become ready in time.\n"
        f"Last slot health: {json.dumps(last_slot, ensure_ascii=False)}\n"
        f"Last gateway health: {json.dumps(last_gateway, ensure_ascii=False)}"
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Sync current Chrome Google cookies into local and remote Gemini account env files.",
    )
    parser.add_argument("--account", type=int, default=1, help="Account file number, e.g. 1 for envs/account1.env.")
    parser.add_argument("--account-index", type=int, default=2, help="Google multi-account index, e.g. 2 for /u/2.")
    parser.add_argument("--remote", default=os.getenv("SYNC_REMOTE", DEFAULT_REMOTE))
    parser.add_argument("--remote-root", default=os.getenv("SYNC_REMOTE_ROOT", DEFAULT_REMOTE_ROOT))
    parser.add_argument("--local-envs", default=str(DEFAULT_LOCAL_ENVS))
    parser.add_argument("--worker-name", default=os.getenv("SYNC_WORKER_NAME", DEFAULT_WORKER_CONTAINER))
    parser.add_argument("--gateway-name", default=os.getenv("SYNC_GATEWAY_NAME", DEFAULT_GATEWAY_CONTAINER))
    parser.add_argument("--sudo-password", default=os.getenv("SYNC_SUDO_PASSWORD", ""))
    parser.add_argument("--skip-remote", action="store_true", help="Only update the local env file.")
    parser.add_argument("--skip-restart", action="store_true", help="Update remote env but do not restart containers.")
    parser.add_argument("--timeout", type=int, default=150, help="Seconds to wait for remote recovery.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    psid, psidts = load_google_cookies()

    local_env_path = Path(args.local_envs) / f"account{args.account}.env"
    rendered = write_local_env(
        local_env_path,
        psid=psid,
        psidts=psidts,
        account_index=args.account_index,
    )
    print(f"[local] updated {local_env_path}")

    if args.skip_remote:
        return 0

    if not args.sudo_password and not args.skip_restart:
        raise SystemExit("Missing sudo password. Pass --sudo-password or set SYNC_SUDO_PASSWORD.")

    remote_env_path = f"{args.remote_root}/envs/account{args.account}.env"
    write_remote_env(args.remote, remote_env_path, rendered_env=rendered)
    print(f"[remote] updated {args.remote}:{remote_env_path}")

    if args.skip_restart:
        return 0

    restart_remote(args.remote, args.sudo_password, args.worker_name, args.gateway_name)
    print(f"[remote] restarted {args.worker_name} {args.gateway_name}")

    slot_health, gateway_health = wait_for_remote_ready(args.remote, args.account, args.timeout)
    print(f"[remote] slot health: {json.dumps(slot_health, ensure_ascii=False)}")
    print(f"[remote] gateway health: {json.dumps(gateway_health, ensure_ascii=False)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
