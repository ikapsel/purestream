from __future__ import annotations

import asyncio
import logging
import math
import time
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from typing import Any

from .db import Database

log = logging.getLogger("purestream.scheduler")

WEEKDAY_HU = (
    "Hétfő",
    "Kedd",
    "Szerda",
    "Csütörtök",
    "Péntek",
    "Szombat",
    "Vasárnap",
)


def compute_next_trigger(
    alarm: dict[str, Any], now: datetime | None = None
) -> tuple[int | None, str]:
    if not alarm.get("enabled"):
        return None, ""
    raw_time = str(alarm.get("time_hhmm") or "").strip()
    if ":" not in raw_time:
        return None, ""
    parts = raw_time.split(":", 1)
    if not (parts[0].isdigit() and parts[1].isdigit()):
        return None, ""
    hour, minute = int(parts[0]), int(parts[1])
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None, ""

    ref = now or datetime.now()
    days = [int(d) for d in (alarm.get("days") or []) if 0 <= int(d) <= 6]
    today_str = ref.strftime("%Y-%m-%d")
    last_trig = str(alarm.get("last_triggered_date") or "")

    for offset in range(8):
        cand_date = ref.date() + timedelta(days=offset)
        cand = datetime(
            cand_date.year,
            cand_date.month,
            cand_date.day,
            hour,
            minute,
            0,
            tzinfo=ref.tzinfo,
        )
        if days and cand.weekday() not in days:
            continue
        if offset == 0 and last_trig == today_str:
            continue
        if cand <= ref:
            continue
        if offset == 0:
            label = f"Ma {raw_time}"
        elif offset == 1:
            label = f"Holnap {raw_time}"
        else:
            label = f"{WEEKDAY_HU[cand.weekday()]} {raw_time}"
        return int(cand.timestamp() * 1000), label

    return None, ""


class SchedulerService:
    """Manages persistent Alarm schedules and a monotonic-clock Sleep Timer."""

    def __init__(
        self,
        db: Database,
        on_alarm_trigger: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
        on_sleep_expire: Callable[[], Awaitable[None]] | None = None,
        on_change: Callable[[], Awaitable[None]] | None = None,
        get_nightly_rescan_config: Callable[[], tuple[bool, str]] | None = None,
        on_nightly_rescan: Callable[[], Awaitable[None]] | None = None,
    ) -> None:
        self.db = db
        self._on_alarm_trigger = on_alarm_trigger
        self._on_sleep_expire = on_sleep_expire
        self._on_change = on_change
        self._get_nightly_rescan_config = get_nightly_rescan_config
        self._on_nightly_rescan = on_nightly_rescan
        self._last_rescan_date: str = ""
        self._sleep_end_mono: float | None = None
        self._sleep_duration_sec: int = 0
        self._task: asyncio.Task[None] | None = None
        self._stopping = False

    async def start(self) -> None:
        if self._task and not self._task.done():
            return
        self._stopping = False
        self._task = asyncio.create_task(self._loop(), name="purestream-scheduler")

    async def stop(self) -> None:
        self._stopping = True
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    def set_sleep(self, minutes: float = 0, seconds: int = 0) -> dict[str, Any]:
        total = int(round(float(minutes or 0) * 60)) + int(seconds or 0)
        if total < 1 or total > 480 * 60:
            raise ValueError("Az időtartam 1 másodperc és 480 perc között lehet.")
        self._sleep_duration_sec = total
        self._sleep_end_mono = time.monotonic() + total
        return self.get_sleep_state()

    def extend_sleep(self, add_minutes: int = 15) -> dict[str, Any]:
        add_sec = max(1, int(add_minutes or 15)) * 60
        max_sec = 480 * 60
        if self._sleep_end_mono is None:
            total = min(add_sec, max_sec)
            self._sleep_duration_sec = total
            self._sleep_end_mono = time.monotonic() + total
        else:
            rem = max(0.0, self._sleep_end_mono - time.monotonic())
            new_rem = min(rem + add_sec, float(max_sec))
            self._sleep_duration_sec = max(self._sleep_duration_sec, int(math.ceil(new_rem)))
            self._sleep_end_mono = time.monotonic() + new_rem
        return self.get_sleep_state()

    def cancel_sleep(self) -> dict[str, Any]:
        self._sleep_end_mono = None
        self._sleep_duration_sec = 0
        return self.get_sleep_state()

    def get_sleep_state(self) -> dict[str, Any]:
        if self._sleep_end_mono is None:
            return {
                "active": False,
                "remaining_sec": 0,
                "duration_sec": 0,
                "ends_at_ms": None,
            }
        rem = max(0, int(math.ceil(self._sleep_end_mono - time.monotonic())))
        if rem <= 0:
            return {
                "active": False,
                "remaining_sec": 0,
                "duration_sec": 0,
                "ends_at_ms": None,
            }
        return {
            "active": True,
            "remaining_sec": rem,
            "duration_sec": self._sleep_duration_sec,
            "ends_at_ms": int((time.time() + rem) * 1000),
        }

    async def get_alarms_state(self, now: datetime | None = None) -> dict[str, Any]:
        ref = now or datetime.now()
        rows = await self.db.list_alarms()
        enriched: list[dict[str, Any]] = []
        next_alarm: dict[str, Any] | None = None
        active_count = 0
        for row in rows:
            next_ms, next_label = compute_next_trigger(row, now=ref)
            item = {
                **row,
                "next_trigger_at_ms": next_ms,
                "next_trigger_label": next_label,
            }
            enriched.append(item)
            if item["enabled"]:
                active_count += 1
                if next_ms is not None:
                    if next_alarm is None or next_ms < next_alarm["next_trigger_at_ms"]:
                        next_alarm = item
        return {
            "alarms": enriched,
            "active_count": active_count,
            "next_alarm": next_alarm,
        }

    async def check_alarms(self, now: datetime | None = None) -> list[dict[str, Any]]:
        ref = now or datetime.now()
        cur_hhmm = ref.strftime("%H:%M")
        cur_date = ref.strftime("%Y-%m-%d")
        cur_wd = ref.weekday()

        alarms = await self.db.list_alarms()
        triggered: list[dict[str, Any]] = []
        for alarm in alarms:
            if not alarm.get("enabled"):
                continue
            if alarm.get("time_hhmm") != cur_hhmm:
                continue
            if alarm.get("last_triggered_date") == cur_date:
                continue
            days = alarm.get("days") or []
            if days and cur_wd not in days:
                continue

            patch: dict[str, Any] = {"last_triggered_date": cur_date}
            if not days:
                patch["enabled"] = False
            updated = await self.db.update_alarm(alarm["id"], patch)
            target = updated or {**alarm, **patch}
            triggered.append(target)
            if self._on_alarm_trigger:
                try:
                    await self._on_alarm_trigger(target)
                except Exception as exc:
                    log.exception("Alarm trigger failed (%s): %s", alarm["id"], exc)
        return triggered

    async def _check_nightly_rescan(self) -> None:
        if not self._get_nightly_rescan_config or not self._on_nightly_rescan:
            return
        enabled, target_hhmm = self._get_nightly_rescan_config()
        if not enabled or not target_hhmm:
            return
        now = datetime.now()
        cur_date = now.strftime("%Y-%m-%d")
        if now.strftime("%H:%M") == target_hhmm.strip() and cur_date != self._last_rescan_date:
            self._last_rescan_date = cur_date
            try:
                await self._on_nightly_rescan()
            except Exception as exc:
                log.exception("Nightly rescan failed: %s", exc)

    async def _loop(self) -> None:
        while not self._stopping:
            await asyncio.sleep(1.0)
            try:
                if self._sleep_end_mono is not None and time.monotonic() >= self._sleep_end_mono:
                    self._sleep_end_mono = None
                    self._sleep_duration_sec = 0
                    if self._on_sleep_expire:
                        await self._on_sleep_expire()
                await self.check_alarms()
                await self._check_nightly_rescan()
            except asyncio.CancelledError:
                break
            except Exception as exc:
                log.exception("Scheduler loop error: %s", exc)
