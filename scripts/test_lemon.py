"""使用合成数据验证柠檬轻语备份的解析、上传和用户隔离。"""

import json
import unittest
from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import AsyncMock, patch

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from mirobody.collect import observations as obs
from mirobody.utils import db

from ironm_agent import lemon, web


def backup(records):
    return json.dumps({"app": "lemon-local", "version": 1, "records": records}).encode()


class LemonImportTest(unittest.IsolatedAsyncioTestCase):
    def test_allowlist(self):
        rows = [dict(id=str(i), type=k, date="2025-01-01", time="08:01", v=value)
                for i, (k, value) in enumerate(zip(lemon.FIELDS, [80, 91, 90, 30, 45, 32, 5.6], strict=True))]
        last = rows[-1]
        drafts, counts = lemon.parse(backup([*rows, last, dict(last, v=6), dict(last, v=True),
                                             dict(last, time="27:01"), dict(last, type="weight"), None]))
        self.assertEqual(len(drafts), 7)
        self.assertEqual(counts, dict(added=0, duplicates=1, conflicts=1, invalid=3, ignored=1))
        self.assertEqual(drafts["6"].unit_text, "mmol/L")

    async def test_upload(self):
        app = FastAPI()
        app.include_router(web.router)
        app.dependency_overrides[web._verify()] = lambda: "owner"
        path = "/iron/api/import/lemon"
        row = dict(id="a", type="bloodSugar", date="2025-01-01", time="08:01", v=5.6)
        existing = dict(source_record_id="a", name_text="bloodGlucoses", observed_start=datetime(2025, 1, 1, 0, 1, tzinfo=UTC),
                        tz="Asia/Shanghai", value_num=Decimal("5.6"))
        with (
            patch.object(obs, "user_tz", AsyncMock(return_value="Asia/Shanghai")),
            patch.object(db, "execute_query", AsyncMock(return_value=[existing])) as query,
            patch.object(obs, "ingest", AsyncMock(return_value=obs.Report(inserted=1))) as ingest,
        ):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                for name, data in [("bad.zip", b"{}"), ("bad.json", b"{"), ("bad.json", b'{}')]:
                    self.assertEqual((await client.post(path, files={"file": (name, data)})).status_code, 400)
                ingest.assert_not_awaited()
                raw = backup([row, dict(row, id="b", time="09:01")])
                res = await client.post(path, files={"file": ("test.json", raw)})
                self.assertEqual(res.status_code, 200)
                self.assertEqual(res.json(), dict(added=1, duplicates=1, conflicts=0, ignored=0, invalid=0))
                self.assertEqual(query.await_args.args[1]["uid"], "owner")
                uid, drafts, origin = ingest.await_args.args
                self.assertEqual((uid, origin.vendor), ("owner", "lemon"))
                self.assertEqual([d.source_record_id for d in drafts], ["b"])
                ingest.return_value = obs.Report(rejected={obs.REJECT_WRITE_ERROR: 1})
                self.assertEqual((await client.post(path, files={"file": ("test.json", raw)})).status_code, 400)
