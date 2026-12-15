#!/usr/bin/env python3
"""Ping hosts every N seconds and notify Discord/Telegram when unreachable."""

from __future__ import annotations

import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path


def _parse_hosts(raw_hosts: object) -> list[tuple[str, str]]:
    if not isinstance(raw_hosts, list) or not raw_hosts:
        raise ValueError("config 'hosts' must be a non-empty list")
    parsed: list[tuple[str, str]] = []
    for item in raw_hosts:
        if isinstance(item, str) and item.strip():
            host = item.strip()
            parsed.append((host, host))
        elif isinstance(item, dict) and isinstance(item.get("host"), str) and item["host"].strip():
            host = item["host"].strip()
            name = (item.get("name") or "").strip() if isinstance(item.get("name"), str) else ""
            label = f"{name} ({host})" if name else host
            parsed.append((host, label))
        else:
            raise ValueError("each host must be a non-empty string or {'host': '...', 'name': '...'}")
    return parsed


def load_config(path: Path) -> dict:
    with path.open(encoding="utf-8") as f:
        cfg = json.load(f)
    hosts = _parse_hosts(cfg.get("hosts"))
    interval = cfg.get("interval_seconds", 30)
    timeout = cfg.get("timeout_seconds", 2)
    fail_threshold = cfg.get("fail_threshold", 3)
    if not isinstance(interval, (int, float)) or interval <= 0:
        raise ValueError("config 'interval_seconds' must be a positive number")
    if not isinstance(timeout, (int, float)) or timeout <= 0:
        raise ValueError("config 'timeout_seconds' must be a positive number")
    if isinstance(fail_threshold, bool) or not isinstance(fail_threshold, int) or fail_threshold < 1:
        raise ValueError("config 'fail_threshold' must be a positive integer")
    telegram = cfg.get("telegram") or {}
    if not isinstance(telegram, dict):
        raise ValueError("config 'telegram' must be an object")
    return {
        "hosts": hosts,
        "interval_seconds": interval,
        "timeout_seconds": timeout,
        "fail_threshold": fail_threshold,
        "discord_webhook": (cfg.get("discord_webhook") or "").strip(),
        "telegram": telegram,
    }


def is_host_up(host: str, timeout: int | float = 2) -> bool:
    if sys.platform == "win32":
        cmd = ["ping", "-n", "1", "-w", str(int(timeout * 1000)), host]
    else:
        cmd = ["ping", "-c", "1", "-W", str(max(1, int(timeout))), "--", host]
    try:
        res = subprocess.run(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=timeout + 2,
        )
        return res.returncode == 0
    except (subprocess.TimeoutExpired, OSError):
        return False


def post_json(url: str, payload: dict, timeout: int = 10) -> None:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            # Discord rejects the default Python-urllib User-Agent with 403.
            "User-Agent": "ping-notify/1.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout):
        pass


def notify(cfg: dict, message: str) -> None:
    discord_url = cfg["discord_webhook"]
    if discord_url:
        try:
            post_json(discord_url, {"content": message})
        except (urllib.error.URLError, OSError) as e:
            print(f"[error] Discord notify failed: {e}", file=sys.stderr)

    tg = cfg["telegram"]
    token = (tg.get("bot_token") or "").strip()
    chat_id = str(tg.get("chat_id") or "").strip()
    if token and chat_id:
        tg_url = f"https://api.telegram.org/bot{token}/sendMessage"
        try:
            post_json(tg_url, {"chat_id": chat_id, "text": message})
        except (urllib.error.URLError, OSError) as e:
            print(f"[error] Telegram notify failed: {e}", file=sys.stderr)


def check_once(cfg: dict, fail_counts: dict[str, int]) -> None:
    # shortcut: sequential pings, switch to ThreadPoolExecutor if monitoring >10 hosts
    threshold = cfg["fail_threshold"]
    for host, label in cfg["hosts"]:
        if is_host_up(host, cfg["timeout_seconds"]):
            if fail_counts.pop(host, 0) >= threshold:
                msg = f"Host back online: {label}"
                print(f"[ok] {msg}", file=sys.stderr)
                notify(cfg, msg)
        else:
            count = fail_counts.get(host, 0) + 1
            fail_counts[host] = count
            if count == threshold:
                msg = f"Host unreachable: {label}"
                print(f"[alert] {msg}", file=sys.stderr)
                notify(cfg, msg)


def main() -> int:
    config_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("config.json")
    try:
        cfg = load_config(config_path)
    except (OSError, ValueError, json.JSONDecodeError) as e:
        print(f"Failed to load {config_path}: {e}", file=sys.stderr)
        return 1

    fail_counts: dict[str, int] = {}
    print(f"Monitoring {len(cfg['hosts'])} host(s) every {cfg['interval_seconds']}s...")
    try:
        while True:
            started = time.monotonic()
            check_once(cfg, fail_counts)
            sleep_for = cfg["interval_seconds"] - (time.monotonic() - started)
            if sleep_for > 0:
                time.sleep(sleep_for)
    except KeyboardInterrupt:
        print("\nStopped.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
