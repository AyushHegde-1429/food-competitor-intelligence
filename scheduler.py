"""Polite sequential collection scheduling with per-host circuit breakers."""

from __future__ import annotations

import argparse
import json
import os
import random
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Iterable
from urllib.parse import urlsplit

import httpx

import database
from configurations import CollectionConfiguration, get_executable_configurations


@dataclass(frozen=True)
class ScheduleSettings:
    interval_minutes: int = 180
    host_min_delay_seconds: float = 5.0
    host_jitter_seconds: float = 3.0
    blocked_cooldown_hours: float = 12.0
    platforms: frozenset[str] = frozenset({"noon food"})

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> ScheduleSettings:
        values = os.environ if env is None else env
        interval = int(values.get("SCHEDULE_INTERVAL_MINUTES", "180"))
        host_delay = float(values.get("SCHEDULE_HOST_MIN_DELAY_SECONDS", "5"))
        jitter = float(values.get("SCHEDULE_HOST_JITTER_SECONDS", "3"))
        cooldown = float(values.get("SCHEDULE_BLOCK_COOLDOWN_HOURS", "12"))
        platforms = frozenset(
            platform.strip().casefold()
            for platform in values.get("SCHEDULE_PLATFORMS", "Noon Food").split(",")
            if platform.strip()
        )
        if interval < 60:
            raise ValueError("SCHEDULE_INTERVAL_MINUTES must be at least 60")
        if host_delay < 0 or jitter < 0:
            raise ValueError("Host delay and jitter settings must not be negative")
        if cooldown <= 0:
            raise ValueError("SCHEDULE_BLOCK_COOLDOWN_HOURS must be greater than zero")
        return cls(interval, host_delay, jitter, cooldown, platforms)


class HostCircuitBreaker:
    def __init__(self, *, cooldown: timedelta, threshold: int = 2):
        self.cooldown = cooldown
        self.threshold = threshold
        self._consecutive_block_responses: dict[str, int] = {}
        self._blocked_until: dict[str, datetime] = {}

    def is_blocked(self, host: str, now: datetime) -> bool:
        blocked_until = self._blocked_until.get(host)
        if blocked_until is None:
            return False
        if now < blocked_until:
            return True
        self._blocked_until.pop(host, None)
        self._consecutive_block_responses.pop(host, None)
        return False

    def record_response(self, host: str, status_code: int | None, now: datetime) -> bool:
        if status_code in {403, 429}:
            count = self._consecutive_block_responses.get(host, 0) + 1
            self._consecutive_block_responses[host] = count
            if count >= self.threshold:
                self._blocked_until[host] = now + self.cooldown
                return True
            return False
        self._consecutive_block_responses.pop(host, None)
        return False

    def record_success(self, host: str) -> None:
        self._consecutive_block_responses.pop(host, None)

    def blocked_hosts(self, now: datetime) -> list[str]:
        for host in tuple(self._blocked_until):
            self.is_blocked(host, now)
        return sorted(self._blocked_until)


def _host(url: str | None) -> str:
    if not url:
        return "unknown"
    return (urlsplit(url).hostname or "unknown").casefold()


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _parse_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def save_heartbeat(
    *,
    last_run_at: str,
    targets_ok: int,
    targets_failed: int,
    blocked_hosts: list[str],
) -> None:
    conn = database.connect_database()
    try:
        conn.execute(
            """
            INSERT INTO scheduler_heartbeat
                (id, last_run_at, targets_ok, targets_failed, blocked_hosts)
            VALUES (1, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                last_run_at = excluded.last_run_at,
                targets_ok = excluded.targets_ok,
                targets_failed = excluded.targets_failed,
                blocked_hosts = excluded.blocked_hosts
            """,
            (last_run_at, targets_ok, targets_failed, json.dumps(blocked_hosts)),
        )
        conn.commit()
    finally:
        conn.close()


def collection_health(
    *, now: datetime | None = None, settings: ScheduleSettings | None = None,
) -> dict[str, Any]:
    current_time = now or _now_utc()
    schedule_settings = settings or ScheduleSettings.from_env()
    threshold = timedelta(minutes=2 * schedule_settings.interval_minutes)
    conn = database.connect_database()
    try:
        heartbeat_row = conn.execute(
            "SELECT last_run_at, targets_ok, targets_failed, blocked_hosts "
            "FROM scheduler_heartbeat WHERE id = 1"
        ).fetchone()
        snapshots = database.get_latest_usable_snapshots(conn)
    finally:
        conn.close()
    heartbeat = (
        {
            "last_run_at": heartbeat_row[0],
            "targets_ok": heartbeat_row[1],
            "targets_failed": heartbeat_row[2],
            "blocked_hosts": json.loads(heartbeat_row[3]),
        }
        if heartbeat_row
        else {
            "last_run_at": None,
            "targets_ok": 0,
            "targets_failed": 0,
            "blocked_hosts": [],
        }
    )
    latest_by_platform: dict[str, str] = {}
    for row in snapshots:
        platform = row["platform"]
        collected_at = row["collected_at"]
        current = latest_by_platform.get(platform)
        if current is None or collected_at > current:
            latest_by_platform[platform] = collected_at
    platforms = []
    for platform in sorted(set(latest_by_platform) | {"Talabat", "Noon Food"}):
        collected_at = latest_by_platform.get(platform)
        collected_time = _parse_timestamp(collected_at)
        age_seconds = (
            max(0.0, (current_time - collected_time).total_seconds())
            if collected_time is not None
            else None
        )
        platforms.append(
            {
                "platform": platform,
                "last_successful_snapshot_at": collected_at,
                "age_seconds": age_seconds,
                "stale": age_seconds is None or age_seconds > threshold.total_seconds(),
            }
        )
    return {
        **heartbeat,
        "interval_minutes": schedule_settings.interval_minutes,
        "platforms": platforms,
    }


class CollectionScheduler:
    def __init__(
        self,
        *,
        settings: ScheduleSettings | None = None,
        configurations: Iterable[CollectionConfiguration] | None = None,
        run_target: Callable[..., dict[str, Any]] | None = None,
        sleep: Callable[[float], None] = time.sleep,
        jitter: Callable[[float, float], float] = random.uniform,
        monotonic: Callable[[], float] = time.monotonic,
        now: Callable[[], datetime] = _now_utc,
    ):
        self.settings = settings or ScheduleSettings.from_env()
        configured_targets = (
            configurations if configurations is not None else get_executable_configurations()
        )
        self.configurations = [
            configuration
            for configuration in configured_targets
            if configuration.platform.strip().casefold() in self.settings.platforms
        ]
        self.run_target = run_target or database.execute_collection_run
        self.sleep = sleep
        self.jitter = jitter
        self.monotonic = monotonic
        self.now = now
        self.breaker = HostCircuitBreaker(
            cooldown=timedelta(hours=self.settings.blocked_cooldown_hours)
        )
        self._last_request_started: dict[str, float] = {}

    def _wait_for_host(self, host: str) -> None:
        last_started = self._last_request_started.get(host)
        if last_started is None:
            return
        elapsed = self.monotonic() - last_started
        required_delay = self.settings.host_min_delay_seconds + self.jitter(
            0.0, self.settings.host_jitter_seconds
        )
        remaining = required_delay - elapsed
        if remaining > 0:
            self.sleep(remaining)

    def _blocked_run(self, configuration: CollectionConfiguration) -> dict[str, Any]:
        timestamp = self.now().astimezone(timezone.utc).isoformat()
        run = database.record_collection_run(
            platform=configuration.platform,
            country=configuration.country,
            city=configuration.city,
            restaurant=configuration.restaurant,
            location=configuration.location,
            started_at=timestamp,
            completed_at=timestamp,
            duration_seconds=0.0,
            status="blocked",
            snapshot_id=None,
            items_collected=0,
            error_message="Host circuit breaker is open; target skipped",
        )
        return {"status": "blocked", "run": run}

    def run_once(self) -> dict[str, Any]:
        database.create_database()
        targets_ok = 0
        targets_failed = 0
        for configuration in self.configurations:
            host = _host(configuration.url)
            now = self.now()
            if self.breaker.is_blocked(host, now):
                result = self._blocked_run(configuration)
            else:
                self._wait_for_host(host)
                self._last_request_started[host] = self.monotonic()

                def failure_status(exc: Exception) -> str:
                    status_code = (
                        exc.response.status_code
                        if isinstance(exc, httpx.HTTPStatusError)
                        else None
                    )
                    blocked = self.breaker.record_response(host, status_code, self.now())
                    return "blocked" if blocked else "failed"

                result = self.run_target(
                    configuration=configuration,
                    continue_on_error=True,
                    failure_status=failure_status,
                )
                if result.get("status") == "success":
                    self.breaker.record_success(host)
            if result.get("status") == "success":
                targets_ok += 1
            else:
                targets_failed += 1
        last_run_at = self.now().astimezone(timezone.utc).isoformat()
        blocked_hosts = self.breaker.blocked_hosts(self.now())
        save_heartbeat(
            last_run_at=last_run_at,
            targets_ok=targets_ok,
            targets_failed=targets_failed,
            blocked_hosts=blocked_hosts,
        )
        return {
            "last_run_at": last_run_at,
            "targets_ok": targets_ok,
            "targets_failed": targets_failed,
            "blocked_hosts": blocked_hosts,
        }

    def run_loop(self) -> None:
        while True:
            self.run_once()
            self.sleep(self.settings.interval_minutes * 60)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Schedule sequential Cartly collection")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--once", action="store_true", help="Run the target list once")
    mode.add_argument("--loop", action="store_true", help="Run repeatedly at the configured interval")
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    try:
        scheduler = CollectionScheduler()
        if args.once:
            print(json.dumps(scheduler.run_once(), indent=2))
        else:
            scheduler.run_loop()
    except (OSError, sqlite3.Error, ValueError) as exc:
        print(f"Scheduler failed: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
