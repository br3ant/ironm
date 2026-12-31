"""体检报告明细。保留每次报告的原值、单位和参考范围。"""

import json
import re
from typing import Any

from ironm_agent.healthdata import lab_verdict

# 同一文件可能有多页。只关联本人文件，旧版分页后缀不参与分组。
_SQL = """
SELECT o.id, o.local_date, o.series_id, o.local_key, o.name_text, o.value_text, o.unit_text,
       o.modality, o.panel_text, o.method_text, o.specimen_text, o.ref_text, o.ref_low, o.ref_high,
       o.value_num, o.comparator, o.flag_text, o.code, o.display_zh,
       dense_rank() OVER (ORDER BY split_part(o.source_ref, '_#_', 1)) AS report_id,
       CASE WHEN min(o.local_date) OVER doc = max(o.local_date) OVER doc THEN o.local_date
            ELSE coalesce(max(e.report_date) OVER doc, max(o.local_date) OVER doc) END AS doc_date,
       decrypt_content(f.file_name) AS title
  FROM v_observation o
  LEFT JOIN th_extraction e ON e.id = o.extraction_id AND e.user_id = o.user_id
  LEFT JOIN th_files f ON f.user_id = o.user_id AND f.file_key = split_part(substr(o.source_ref, 10), '_#_', 1)
 WHERE o.user_id = :uid AND o.modality IN ('lab-report', 'llm-unverified')
   AND NOT coalesce(f.is_del, false) AND o.value_text <> ''
 WINDOW doc AS (PARTITION BY split_part(o.source_ref, '_#_', 1))
 -- 报告按日期从新到旧；报告内按原报告的先后（row_ix）排，不再倒着显示。
 ORDER BY doc_date DESC, split_part(o.source_ref, '_#_', 1), o.row_ix NULLS LAST, o.id
"""

# 先匹配标本和专门检查，避免尿葡萄糖、尿白细胞、尿素呼气试验被分到血液生化。
_GROUPS = {
    "尿常规": r"尿(亚硝酸盐|比重|液颜色|胆原|蛋白|透明度|隐血|潜血|酮体|管型|结晶|红细胞|白细胞|胆红素|葡萄糖|酸碱度|糖|沉渣|液分析)",
    "幽门螺杆菌": r"尿素呼气试验|幽门螺杆菌|\bUBT\b",
    "肿瘤标志物": r"甲胎蛋白|癌胚抗原|前列腺特异性抗原|糖类抗原|\b(AFP|CEA|[tf]?PSA|CA[ -]?(125|19-9|15-3))\b",
    "心血管与心肌酶": r"同型半胱氨酸|肌酸激酶|乳酸脱氢酶|羟基丁酸脱氢酶|肌钙蛋白|\b(HCY|CK|LDH)\b",
    "血型": r"血型|\bABO\b",
    "糖代谢": r"血糖|葡萄糖|糖化血红蛋白|胰岛素|\b(GLU|HbA1c|FPG)\b",
    "血脂": r"胆固醇|甘油三酯|脂蛋白|\b(TC|TG|HDL|LDL)\b",
    "肝功能": r"转氨酶|氨基转移酶|胆红素|白蛋白|谷氨酰|碱性磷酸酶|\b(ALT|AST|GGT|ALP)\b",
    "肾功能": r"肌酐|尿素|尿酸|肾小球|胱抑素|\b(eGFR|BUN|CREA)\b",
    "血常规": r"血红蛋白|红细胞|白细胞|血小板|粒细胞|淋巴细胞|单核细胞|\b(WBC|RBC|HGB|PLT)\b",
    "甲状腺功能": r"甲状腺素|甲状腺激素|甲状腺球蛋白|\b(TSH|FT3|FT4)\b",
    "病史与综合评估": r"既往史|家族史|病史|高血压史|诊断|中医体质|睡眠质量",
    "心电图": r"心电图|P-?R间期|QRS|电轴|^(QTc?|RV5.*|SV1|HR)$",
    "一般检查": r"身高|体重|血压|脉压|收缩压|舒张压|^心率$|脉搏|腰围|臀围|\bBMI\b",
    "眼科": r"视力|视网膜|视乳头|眼球|眼睑|角膜|结膜|巩膜|虹膜|前房|晶状体|玻璃体|黄斑|色觉|瞳孔|泪器|眼底|眼压",
    "耳鼻喉科": r"外耳道|耳廓|鼓膜|乳突|鼻中隔|鼻外形|鼻甲|鼻窦|鼻腔|咽部|口咽|悬雍垂|扁桃体|听力",
    "口腔科": r"口腔|牙|龋齿|义齿|缺齿|腮腺|颞下颌|^舌$",
    "外科检查": r"皮肤|浅表淋巴结|乳房|四肢关节|外生殖器|肛门|脊柱|^甲状腺$|^前列腺$",
    "内科检查": r"^(心脏|肺|肝|胆|肾|脾)-|腹壁|膝反射|胸廓",
}


def category(name: str, method: str) -> str:
    # 影像按检查部位分组，不能把甲状腺彩超当作甲功化验。
    if method.lower() == "imaging" or re.search(r"彩超|超声|[TL]I?-?RADS|Lung-RADS", name, re.I):
        if re.search(r"肺|胸|纵隔|气管|肋膈|膈面|心影|大血管|CT值|Lung-RADS", name, re.I):
            return "胸部影像"
        if re.search(r"颈椎|椎体|椎间|椎管|椎旁|骨质", name):
            return "脊柱与骨骼影像"
        if re.search(r"甲状腺|TI-RADS|峡部", name, re.I):
            return "甲状腺影像"
        if re.search(r"肝|胆|胰|脾|门静脉", name):
            return "腹部影像"
        if re.search(r"肾|前列腺|膀胱|输尿管", name):
            return "泌尿系统影像"
        return "影像检查"
    return next((group for group, pattern in _GROUPS.items() if re.search(pattern, name, re.I)), "其他")


def item(r: dict[str, Any]) -> dict[str, str]:
    name = r["name_text"] or r["display_zh"] or r["code"] or "未命名项目"
    group = r["panel_text"] or category(name, r["method_text"])
    # 同名不同单位或标本不能直接连线。原文未核实的结果单列，不能算作异常或趋势点。
    identity = [r["series_id"] or r["local_key"], r["unit_text"], r["specimen_text"]]
    flag = ""
    state = "unknown"
    if r["modality"] == "llm-unverified":
        state = "pending"
        name += "（待核对）"
        identity.append(r["id"])
    else:
        printed = r["flag_text"].strip().lower()
        value = None if r["comparator"] else r["value_num"]
        verdict = lab_verdict(value, r["ref_low"], r["ref_high"], printed)
        flag = {"偏高": "high", "偏低": "low"}.get(verdict, "")
        if printed in {"a", "abnormal", "异常"}:
            flag = "abnormal"
        if flag:
            state = "abnormal"
        elif verdict == "正常" or printed in {"n", "normal", "正常"}:
            state = "normal"
    return {
        "report": str(r["report_id"]), "title": r["title"] or f"体检报告 {r['report_id']}",
        "date": str(r["local_date"]), "reportDate": str(r["doc_date"]),
        "key": json.dumps(identity, ensure_ascii=False),
        "name": name, "value": r["value_text"], "unit": r["unit_text"], "ref": r["ref_text"],
        "flag": flag, "group": group, "state": state,
    }


def annual(items: list[dict[str, str]]) -> list[dict[str, Any]]:
    years: dict[str, dict[str, Any]] = {}
    for row in items:
        if row.get("repeatOf") or row["state"] == "pending":
            continue
        year = row["reportDate"][:4]
        if not year.isdigit():
            continue
        counts = years.setdefault(year, {"year": year, "total": 0, "assessed": 0, "abnormal": 0})
        counts["total"] += 1
        counts["assessed"] += int(row["state"] in {"normal", "abnormal"})
        counts["abnormal"] += int(row["state"] == "abnormal")
    for counts in years.values():
        counts["rate"] = f"{counts['abnormal'] / counts['assessed']:.1%}" if counts["assessed"] else "—"
    return [years[year] for year in sorted(years, reverse=True)]


async def history(user_id: str) -> list[dict[str, str]]:
    from mirobody.utils.db import execute_query

    rows = await execute_query(_SQL, {"uid": str(user_id)}, log_sql=False)
    items = [item(row) for row in rows or []]
    # 有些报告附带上年结果。保留文件中的原文，只排除已有原报告佐证的重复趋势点。
    originals = {(x["key"], x["date"], r["value_num"]) for x, r in zip(items, rows, strict=True)
                 if x["date"] == x["reportDate"] and r["value_num"] is not None and not r["comparator"]}
    for x, r in zip(items, rows, strict=True):
        if x["date"] != x["reportDate"] and not r["comparator"] and (x["key"], x["date"], r["value_num"]) in originals:
            x["repeatOf"] = x["date"]
    return items
