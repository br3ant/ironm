"""Zepp 云端导出 1.0.0。只读取白名单成员，不解压到磁盘，不传给模型。"""

from __future__ import annotations

import asyncio
import json
import logging
import statistics
import zipfile
from collections import defaultdict
from collections.abc import Iterator
from datetime import UTC, date, datetime, time
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from ironm_agent import training
from ironm_agent.ddl import run_ddl
from ironm_agent.imports import ImportFailed, ImportJob

_log = logging.getLogger(__name__)
MAX_UPLOAD = 256 * 1024**2


def parse(path: Path) -> tuple[list[Any], dict[int, training.WorkoutLog], str]:
    from mirobody.collect import observations as obs

    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        if len(names) > 20000 or len(set(names)) != len(names):
            raise ImportFailed("压缩包成员过多或重名，请重新导出")
        manifest, = [n for n in names if n.split("/")[-1] == "manifest.json"]
        root = manifest.removesuffix("manifest.json")
        if archive.getinfo(manifest).file_size > 4 * 1024**2:
            raise ImportFailed("导出清单过大")
        meta = json.loads(archive.read(manifest))
        if meta["exportSchemaVersion"] != "1.0.0":
            raise ImportFailed("目前只支持 Zepp 导出格式 1.0.0")
        zone = ZoneInfo(meta["timeZoneId"])
        lo, hi = (date.fromisoformat(meta["dateRange"][k]) for k in ("start", "end"))
        points: dict[tuple[str, datetime], Any] = {}
        logs: dict[int, training.WorkoutLog] = {}
        budget = 2 * 1024**3

        def rows(kind: str) -> Iterator[dict[str, Any]]:
            nonlocal budget
            files = [n for n in names if n.startswith(root + "health/" + kind + "_") and n.endswith(".jsonl")]
            for file in files:
                budget -= archive.getinfo(file).file_size
                if budget < 0:
                    raise ImportFailed("健康数据解压后超过 2 GB，请分段导出")
                with archive.open(file) as stream:
                    while line := stream.readline(8 * 1024**2):
                        if len(line) >= 8 * 1024**2:
                            raise ImportFailed("单条健康记录过大")
                        yield json.loads(line)

        def midnight(day: str) -> datetime:
            return datetime.combine(date.fromisoformat(day), time(), zone)

        def add(metric: str, at: datetime, value: float, unit: str) -> None:
            if not lo <= at.date() <= hi or type(value) not in (int, float) or not 0 <= value < 1e8:
                raise ImportFailed("健康数据日期或数值无效")
            key = (metric, at)
            if len(points) >= 50000 or (key in points and points[key].value_text != str(value)):
                raise ImportFailed("记录过多或同一时间有不同读数，请检查导出文件")
            points[key] = obs.Draft(metric, at, value_text=str(value), unit_text=unit, tz=str(zone),
                                    grain="day" if metric.startswith("daily") else "instant")

        for r in rows("daily-summary"):
            t = midnight(r["date"])
            if r.get("steps", -1) >= 0:
                add("dailySteps", t, r["steps"], "count")
            if r.get("activeCaloriesInKilocalories", -1) >= 0:
                add("dailyCaloriesActive", t, r["activeCaloriesInKilocalories"], "kcal")
        for r in rows("band-data"):
            t = midnight(r["calendarDate"])
            s = r.get("sleepSummary") or {}
            stages = [s.get(k + "SleepDurationInMinutes", -1) for k in ("deep", "light", "rem")]
            if min(stages) >= 0 and 0 < sum(stages) <= 1440:
                add("dailyTotalSleepTime", t, sum(stages), "min")
            hr = s.get("restingHeartRateInBeatsPerMinute", -1)
            if 20 <= hr <= 240:
                add("dailyRestingHeartRates", t, hr, "count/min")
        for r in rows("body-composition"):
            if str(r["userId"]) != str(meta["userId"]):
                raise ImportFailed("体成分记录与导出账号不一致")
            t = datetime.fromtimestamp(r["measurementTimeInMilliseconds"] / 1000, zone)
            if 0 < r.get("weightInKilograms", 0) < 500:
                add("bodyMass", t, r["weightInKilograms"], "kg")
            if 0 < r.get("bodyFatInPercent", 0) < 100:
                add("bodyFatPercentages", t, r["bodyFatInPercent"], "%")
        # 按当地日聚合；SDNN 未明确单位，不能混入 RMSSD。
        daily: dict[date, dict[int, int]] = defaultdict(dict)
        for index, r in enumerate(rows("hrv-rmssd")):
            if index >= 1_000_000:
                raise ImportFailed("HRV 采样过多，请分段导出")
            stamp = r["startTimeInMilliseconds"]
            day = datetime.fromtimestamp(stamp / 1000, zone).date()
            v = r["rmssdInMilliseconds"]
            if 0 <= v <= 255 and lo <= day <= hi:
                daily[day][stamp] = v
        for day, samples in daily.items():
            add("dailyAvgHrvRMSSD", datetime.combine(day, time(), zone), round(statistics.mean(samples.values()), 3), "ms")
        for file in names:
            if not (file.startswith(root + "workouts/") and file.endswith("/summary.json")):
                continue
            if archive.getinfo(file).file_size > 256 * 1024 or len(logs) >= 5000:
                raise ImportFailed("运动摘要过大，请分段导出")
            r = json.loads(archive.read(file))
            stamp, sec, sport = r["workoutId"], r["activeDurationInSeconds"], r["sportType"]
            t = datetime.fromtimestamp(stamp, zone)
            if not (all(type(n) is int for n in (stamp, sec, sport)) and lo <= t.date() <= hi
                    and 0 < r["endTimeInSeconds"] - stamp <= 86400 and 0 < sec <= 86400 and stamp not in logs):
                raise ImportFailed("运动日期、时长或编号无效")
            # 距离单位和多数运动类型没有可靠映射，不猜测；保留原始类型码和秒数。
            note = [f"Zepp #{sport}", f"{sec}秒"]
            hr, kcal = r.get("averageHeartRateInBeatsPerMinute", 0), r.get("activeCaloriesInKilocalories", 0)
            if 20 <= hr <= 250:
                note.append(f"均心率{hr} bpm")
            if 0 < kcal < 30000:
                note.append(f"{kcal} kcal")
            logs[stamp] = training.WorkoutLog(day=t.date(), at=t.strftime("%H:%M"),
                session="户外跑步" if sport == 1 else f"Zepp 运动{sport}",
                minutes=round(sec / 60) if 60 <= sec <= 18000 else None, note=" · ".join(note))
        if not points and not logs:
            raise ImportFailed("没有找到支持的 Zepp 健康记录或运动摘要")
        return list(points.values()), logs, str(zone)


async def run(user_id: str, upload: Path, job: ImportJob) -> None:
    from mirobody.collect import observations as obs
    from mirobody.utils import db

    try:
        job.stage = "正在检查 Zepp 压缩包"
        try:
            drafts, logs, tz = await asyncio.to_thread(parse, upload)
        except ImportFailed:
            raise
        except Exception as exc:
            raise ImportFailed("无法读取，请上传 Zepp 导出的原始 ZIP，勿解压、加密或改名其他文件") from exc
        job.records = len(drafts) + len(logs)
        days = [d.observed_start.date() for d in drafts] + [log.day for log in logs.values()]
        job.first, job.last = min(days).isoformat(), max(days).isoformat()
        job.stage = "正在导入健康数据"
        # 与首次离线导入保持相同来源和主键。仅使用登录身份，不接受文件指定 IronM 用户。
        origin = obs.Provenance(obs.MODALITY_DEVICE, obs.SOURCE_DEVICE, "device:zepp_export", vendor="zepp")
        report = await obs.ingest(user_id, drafts, origin, user_tz=tz, on_conflict=obs.ON_CONFLICT_VERIFY)
        job.added = job.written = report.inserted
        job.conflicts = report.differs
        if report.rejected:
            raise ImportFailed("部分健康读数未通过校验，已写入的记录会保留，请检查后重试")
        if logs:
            job.stage = "正在导入运动摘要"
            await run_ddl(*training.DDL)
            async with db.transaction() as tx:
                for stamp, log in logs.items():
                    rows = await tx.execute(
                        "INSERT INTO ironm_workout (id,user_id,day,content,created_at)"
                        " VALUES (:id,:uid,:day,encrypt_content(:content),:created) ON CONFLICT (id) DO NOTHING RETURNING id",
                        {"id": f"zepp-{user_id}-{stamp}", "uid": user_id, "day": log.day,
                         "content": json.dumps({"log": log.model_dump(mode="json")}),
                         "created": datetime.fromtimestamp(stamp, UTC)},
                    )
                    job.workouts += len(rows)
        job.state, job.stage = "done", "已完成"
    except ImportFailed as exc:
        job.state, job.error = "failed", str(exc)
    except Exception as exc:
        _log.error("zepp import failed: error_type=%s", type(exc).__name__)
        job.state, job.error = "failed", "导入未完成，请重试，已导入的记录不会重复"
    finally:
        upload.unlink(missing_ok=True)
        job.finished = datetime.now(UTC).isoformat()
        _log.info("zepp import %s: added=%d workouts=%d conflicts=%d", job.state, job.added, job.workouts, job.conflicts)
