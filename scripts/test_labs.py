"""使用合成数据验证体检报告的分类、异常判断和比较键。"""

import unittest

from ironm_agent import lab_history


class LabHistoryTest(unittest.TestCase):
    def test_lab_categories(self):
        cases = {"尿葡萄糖 GLU": "尿常规", "尿白细胞酯酶": "尿常规", "尿酸碱度": "尿常规",
                 "血清尿酸": "肾功能", "尿素呼气试验": "幽门螺杆菌", "糖化血红蛋白": "糖代谢",
                 "总前列腺特异性抗原": "肿瘤标志物", "促甲状腺激素": "甲状腺功能", "未知项目": "其他"}
        for name, group in cases.items():
            self.assertEqual(lab_history.category(name, "laboratory"), group, name)
        self.assertEqual(lab_history.category("甲状腺左叶", "Imaging"), "甲状腺影像")
        self.assertEqual(lab_history.category("其他", "Physiological"), "其他")

    def test_lab_flags_and_comparison(self):
        row = dict(name_text="ALT", value_text="51", value_num=51, unit_text="U/L", series_id="alt",
                   specimen_text="", panel_text="", method_text="laboratory", ref_text="5-40", ref_low=5, ref_high=40,
                   flag_text="", comparator="", modality="lab-report", title="test.pdf", id=1,
                   report_id=1, doc_date="2025-01-02", local_date="2025-01-01")
        item = lab_history.item(row)
        self.assertEqual(item["flag"], "high")
        self.assertEqual(item["group"], "肝功能")
        self.assertEqual(lab_history.item(dict(row, flag_text="L"))["flag"], "low")
        self.assertEqual(lab_history.item(dict(row, comparator="<", value_text="<51"))["flag"], "")
        self.assertNotEqual(lab_history.item(dict(row, unit_text="other"))["key"], item["key"])
        pending = lab_history.item(dict(row, modality="llm-unverified"))
        self.assertFalse(pending["flag"])
        self.assertNotEqual(pending["key"], item["key"])
        self.assertEqual(pending["state"], "pending")
        self.assertEqual(lab_history.item(dict(row, value_num=20))["state"], "normal")
        self.assertEqual(lab_history.item(dict(row, ref_low=None, ref_high=None))["state"], "unknown")

    def test_annual_excludes_unassessed_from_denominator(self):
        row = dict(reportDate="2025-04-01", state="abnormal")
        items = [row, dict(row, reportDate="2025-08-01", state="normal"), dict(row, state="pending"),
                 dict(row, repeatOf="2024-04-01"), dict(row, state="unknown"),
                 dict(row, reportDate="2026-01-01", state="unknown")]
        self.assertEqual(lab_history.annual(items), [
            dict(year="2026", total=1, assessed=0, abnormal=0, rate="—"),
            dict(year="2025", total=3, assessed=2, abnormal=1, rate="50.0%"),
        ])
