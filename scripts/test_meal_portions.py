"""用合成模型回复检查餐照和文字记餐，不调用模型或数据库。"""

import json
import unittest
from unittest.mock import AsyncMock

from ironm_agent.llm import Reply
from ironm_agent.meals import estimate, food_line, sum_lines


class MealPortionTest(unittest.IsolatedAsyncioTestCase):
    async def predict(self, foods, photo=True):
        llm = AsyncMock()
        llm.chat.return_value = Reply(content=json.dumps({"foods": foods}))
        image = {"type": "image_url"} if photo else None
        meal = await estimate(llm, "test", "午餐", image)
        self.assertEqual(llm.chat.await_args.args[0], "vision" if photo else "expert")
        self.assertIsNotNone(meal)
        return meal

    async def test_tray_uses_visible_grams_and_library_nutrition(self):
        meal = await self.predict([
            {"name": "炒青菜", "portion": "一份", "grams": 50, "box": [10, 20, 200, 400]},
            {"name": "炒鸡蛋", "portion": "半份", "grams": 40},
        ])
        self.assertEqual([x.grams for x in meal.foods], [50, 40])
        self.assertEqual(meal.foods[0].box, [10, 20, 200, 400])
        self.assertEqual(meal.foods[0].how, "")
        self.assertEqual(meal.macros, sum_lines([food_line("炒青菜", 50), food_line("炒鸡蛋", 40)]))

    async def test_invalid_photo_grams_fall_back_to_portion(self):
        for grams in (None, -1, 0, 3001, "unknown"):
            meal = await self.predict([{"name": "炒青菜", "portion": "半份", "grams": grams}])
            line = meal.foods[0]
            self.assertEqual(line.grams, round(line.unit_g / 2))
            self.assertEqual(line.how, "按份")

    async def test_text_keeps_standard_portion(self):
        meal = await self.predict([{"name": "炒青菜", "portion": "一份", "grams": 50}], photo=False)
        self.assertEqual(meal.foods[0].grams, meal.foods[0].unit_g)
