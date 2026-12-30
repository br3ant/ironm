"""使用内存餐食验证改名，不写入真实账号。"""

import unittest
from datetime import date
from unittest.mock import AsyncMock, patch

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from ironm_agent import web, web_diet, web_more
from ironm_agent.meals import MealBook, food_line, meal_from


class RenameTest(unittest.IsolatedAsyncioTestCase):
    async def test_rename_only(self):
        app = FastAPI()
        app.include_router(web_diet.router)
        store = MealBook()
        app.dependency_overrides[web._verify()] = lambda: "owner"
        app.dependency_overrides[web_more.meal_store] = lambda: store
        meal = meal_from("晚餐", "Original", [food_line("炒青菜", 50)])
        row = await store.add("owner", date.today(), meal, b"photo", "image/jpeg")
        path = f"/iron/api/meals/{row.id}"
        with patch.object(web_more, "_targets", AsyncMock(return_value=(None, "", None))):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                for body in ({"name": "   "}, {"name": "x" * 41}, {"name": "New", "kind": "午餐"}):
                    self.assertEqual((await client.patch(path, json=body)).status_code, 422)
                result = await client.patch(path, json={"name": " New "})
                self.assertEqual(result.status_code, 200)
                self.assertEqual(result.json()["meals"][0]["name"], "New")
                saved, = await store.day("owner", date.today())
                self.assertEqual(saved.meal, meal.model_copy(update={"name": "New"}))
                self.assertEqual(await store.photo("owner", row.id), (b"photo", "image/jpeg"))
                self.assertIsNone(await store.rename("other", row.id, "Bad"))
                await store.delete("owner", row.id)
                self.assertEqual((await client.patch(path, json={"name": "Bad"})).status_code, 404)
