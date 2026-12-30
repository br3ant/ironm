"""离线测试：使用合成数据，不连接数据库。"""

import json
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from ironm_agent import zepp
from ironm_agent.imports import ImportFailed, ImportJob


class ZeppTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "export.zip"
        with ZipFile(self.path, "w") as z:
            z.writestr("data/manifest.json", json.dumps({
                "exportSchemaVersion": "1.0.0", "timeZoneId": "Asia/Shanghai", "userId": "external",
                "dateRange": {"start": "2026-01-01", "end": "2026-01-01"},
            }))

    def test_local_day_and_summary(self) -> None:
        # UTC 仍是前一天，按上海日期汇总；重复采样不能改变均值。
        ts = 1767196800
        with ZipFile(self.path, "a") as z:
            z.writestr("data/health/daily-summary_test.jsonl", '{"date":"2026-01-01","steps":0}')
            z.writestr("data/health/hrv-rmssd_test.jsonl", "\n".join(json.dumps({
                "startTimeInMilliseconds": (ts + i) * 1000, "rmssdInMilliseconds": n,
            }) for i, n in [(0, 40), (0, 40), (1, 60)]))
            z.writestr("data/workouts/1/summary.json", json.dumps({
                "workoutId": ts, "sportType": 1, "activeDurationInSeconds": 120,
                "endTimeInSeconds": ts + 120, "location": "private-place",
            }))
        points, logs, _ = zepp.parse(self.path)
        self.assertEqual({p.name_text: float(p.value_text) for p in points}, {"dailySteps": 0, "dailyAvgHrvRMSSD": 50})
        self.assertEqual(logs[ts].at, "00:00")
        self.assertEqual(logs[ts].minutes, 2)
        self.assertNotIn("private-place", logs[ts].model_dump_json())

    def test_mixed_owner(self) -> None:
        with ZipFile(self.path, "a") as z:
            z.writestr("data/health/body-composition_test.jsonl", '{"userId":"other"}')
        with self.assertRaises(ImportFailed):
            zepp.parse(self.path)

    async def test_invalid_upload_removed(self) -> None:
        self.path.write_bytes(b"not a zip")
        job = ImportJob(id="test", source="zepp")
        await zepp.run("test", self.path, job)
        self.assertEqual(job.state, "failed")
        self.assertFalse(self.path.exists())


if __name__ == "__main__":
    unittest.main()
