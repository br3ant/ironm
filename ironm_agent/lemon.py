"""柠檬轻语本地备份。只读取六项围度和血糖，不保存原文件或个人资料。"""

import json
import logging
import re
from datetime import datetime
from typing import Any

from mirobody.translate import zone_for

from ironm_agent.imports import ImportFailed
from ironm_agent.readings import KINDS, check

_log = logging.getLogger(__name__)
MAX_BYTES = 8 * 1024 * 1024
SOURCE = "device:lemon_export"
FIELDS = {
    "waistCircum": "waist", "chestCircum": "chest", "hipCircum": "hip", "armCircum": "arm",
    "thighCircum": "thigh", "calfCircum": "calf", "bloodSugar": "glucose",
}
_NAMES = {name: kind for kind in FIELDS.values() for name in KINDS[kind].names}


def parse(raw: bytes) -> tuple[dict[str, Any], dict[str, int]]:
    from mirobody.collect import observations as obs

    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except (ValueError, RecursionError) as exc:
        raise ImportFailed("无法读取，请使用柠檬轻语导出的 JSON 文件") from exc
    if not isinstance(data, dict) or data.get("app") != "lemon-local" or type(data.get("version")) is not int or data["version"] != 1:
        raise ImportFailed("仅支持柠檬轻语 v1 备份")
    records = data.get("records")
    if not isinstance(records, list) or len(records) > 50000:
        raise ImportFailed("备份缺少记录列表或超过 50000 条")
    counts = dict(added=0, duplicates=0, conflicts=0, ignored=0, invalid=0)
    drafts: dict[str, Any] = {}
    for row in records:
        if not isinstance(row, dict) or not isinstance(row.get("type"), str):
            counts["invalid"] += 1
            continue
        kind = FIELDS.get(row["type"])
        if not kind:
            counts["ignored"] += 1
            continue
        rid, value = row.get("id"), row.get("v")
        try:
            if not isinstance(rid, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", rid):
                raise ValueError
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError
            stamp = f"{row.get('date')} {row.get('time')}"
            when = datetime.strptime(stamp, "%Y-%m-%d %H:%M")
            if when.strftime("%Y-%m-%d %H:%M") != stamp:
                raise ValueError
            k = check(kind, value)
        except (ValueError, OverflowError):
            counts["invalid"] += 1
            continue
        draft = obs.Draft(name_text=k.names[-1], observed_start=when, value_text=str(float(value)),
                          unit_text=k.unit, source_record_id=rid, vendor_field=row["type"])
        if rid in drafts:
            counts["duplicates" if draft == drafts[rid] else "conflicts"] += 1
        else:
            drafts[rid] = draft
    return drafts, counts


async def load(user_id: str, raw: bytes) -> dict[str, int]:
    from mirobody.collect import observations as obs
    from mirobody.utils.db import execute_query

    drafts, counts = parse(raw)
    if not drafts:
        return counts
    tz = await obs.user_tz(str(user_id))
    # 底层唯一键包含时间和指标。源记录改过日期或类型时也按原 ID 判重，不生成第二条。
    old = await execute_query(
        "SELECT source_record_id, name_text, observed_start, tz, value_num FROM th_observation "
        "WHERE user_id = :uid AND source_ref = :src AND source_record_id = ANY(:ids) AND amends IS NULL",
        {"uid": str(user_id), "src": SOURCE, "ids": list(drafts)}, log_sql=False,
    )
    for row in old:
        draft = drafts.pop(row["source_record_id"], None)
        if draft is not None:
            same = (row["name_text"] == draft.name_text and float(row["value_num"]) == float(draft.value_text)
                    and row["observed_start"].astimezone(zone_for(row["tz"])).replace(tzinfo=None) == draft.observed_start)
            counts["duplicates" if same else "conflicts"] += 1
    origin = obs.Provenance(obs.MODALITY_DEVICE, obs.SOURCE_DEVICE, SOURCE, vendor="lemon")
    report = await obs.ingest(str(user_id), list(drafts.values()), origin, user_tz=tz, on_conflict=obs.ON_CONFLICT_VERIFY)
    if report.rejected.get(obs.REJECT_WRITE_ERROR):
        raise ImportFailed("部分记录写入失败，已写入的记录会保留，请稍后重新导入")
    counts["added"] = report.inserted
    counts["duplicates"] += report.skipped
    counts["conflicts"] += report.differs
    counts["invalid"] += sum(report.rejected.values())
    _log.info("lemon import: added=%d conflicts=%d invalid=%d", counts["added"], counts["conflicts"], counts["invalid"])
    return counts


async def history(user_id: str) -> list[dict[str, Any]]:
    from mirobody.utils.db import execute_query

    # 使用原始读数和单位，保留同一天的多次测量；化验值单独走报告页面。
    rows = await execute_query(
        "SELECT name_text, value_num, unit_text, local_date, observed_start, tz, source_ref, vendor "
        "FROM v_observation WHERE user_id = :uid AND name_text = ANY(:names) AND value_num IS NOT NULL "
        "AND comparator = '' AND modality IN ('manual', 'device-sensed') ORDER BY observed_start DESC, id DESC",
        {"uid": str(user_id), "names": list(_NAMES)}, log_sql=False,
    )
    result = []
    for r in rows:
        kind = _NAMES[r["name_text"]]
        unit = KINDS[kind].unit
        value = float(r["value_num"])
        if unit == "cm" and r["unit_text"] == "m":
            value = round(value * 100, 4)
        elif unit == "mmol/L" and r["unit_text"] == "mg/dL":
            value = round(value / 18.0156, 2)
        elif unit != r["unit_text"]:
            continue
        source = "柠檬轻语" if r["source_ref"] == SOURCE else r["vendor"] or "手动记录"
        # 原有手记只选择日期，数据库中午的占位时间不应当作实测时间。
        clock = "" if r["source_ref"] == "api:iron-m" else r["observed_start"].astimezone(zone_for(r["tz"])).strftime("%H:%M")
        result.append({"kind": kind, "date": str(r["local_date"]), "value": value, "unit": unit,
                       "time": clock, "source": source})
    return result
