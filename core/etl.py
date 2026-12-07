# -*- coding: utf-8 -*-
"""招聘数据管理：CSV 导入、清洗校验、异常修正

数据流：CSV 文件 -> job_raw（原样留档）-> 清洗管线 -> job_info（标准数据）
"""
import json
import os
import re
import uuid
from datetime import datetime

import pandas as pd

import db
from config import UPLOAD_DIR, SALARY_RE
from core.auth import write_log

# 拉勾 CSV 列名 -> 内部字段名
COLUMN_MAP = {
    "positionId": "position_id", "positionName": "position_name",
    "companyId": "company_id", "companyFullName": "company_name",
    "companySize": "company_size", "industryField": "industry",
    "financeStage": "finance_stage", "positionType": "position_type",
    "city": "city", "district": "district", "salary": "salary_text",
    "workYear": "work_year", "jobNature": "job_nature",
    "education": "education", "positionDetail": "detail",
    "positionAdvantage": "advantage", "create_at": "publish_time",
    "category": "category", "bigcategory": "big_category",
}
# 导入时必须存在的列，缺一列直接判定文件不合法
REQUIRED_COLS = ["positionId", "positionName", "city", "salary", "workYear", "education"]

TAG_RE = re.compile(r"<[^>]+>")
SPACE_RE = re.compile(r"[ \t\u3000]+")


# ----------------------------------------------------------------------
# 单字段清洗函数
# ----------------------------------------------------------------------
def clean_html(text):
    """去标签 + 还原常见实体 + 压缩空行"""
    if not isinstance(text, str):
        return ""
    s = text.replace("<br />", "\n").replace("<br/>", "\n").replace("<br>", "\n")
    s = TAG_RE.sub(" ", s)
    s = (s.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<")
          .replace("&gt;", ">").replace("&quot;", '"'))
    s = SPACE_RE.sub(" ", s)
    s = "\n".join(line.strip() for line in s.splitlines() if line.strip())
    return s.strip()


def parse_salary(text):
    """'25k-40k' -> (25.0, 40.0)；无法解析返回 (None, None)"""
    if not isinstance(text, str):
        return None, None
    nums = re.findall(SALARY_RE, text)
    if len(nums) < 2:
        return None, None
    lo, hi = float(nums[0]), float(nums[1])
    if lo > hi:
        lo, hi = hi, lo
    # 单位异常保护：月薪超过 1000k 视为脏数据
    if hi > 1000:
        return None, None
    return lo, hi


def normalize_edu(text):
    """学历归一到 5 档口径"""
    if not isinstance(text, str):
        return "不限"
    t = text.strip()
    for k in ("博士", "硕士", "本科", "大专", "不限"):
        if k in t:
            return k
    if "中专" in t or "高中" in t:
        return "大专"
    return "不限"


def quality_check(rec):
    """返回 (flags, status)：对已组装好的记录做统一质检，供修正后复检复用"""
    flags = []
    if rec["salary_avg"] is None:
        flags.append("薪资无法解析")
    if not rec["industry"] or rec["industry"] == "未知":
        flags.append("行业缺失")
    if not rec["district"]:
        flags.append("区县缺失")
    if len(rec["detail_clean"] or "") < 20:
        flags.append("描述过短")
    status = ("异常" if "薪资无法解析" in flags
              else "待修正" if flags else "正常")
    return flags, status


# ----------------------------------------------------------------------
# 导入
# ----------------------------------------------------------------------
def validate_file(path):
    """校验表头，返回 (ok, msg)"""
    try:
        head = pd.read_csv(path, encoding="utf-8-sig", nrows=0)
    except Exception as e:
        return False, f"文件无法解析：{e}"
    cols = set(head.columns)
    miss = [c for c in REQUIRED_COLS if c not in cols]
    if miss:
        return False, f"缺少必需列：{'、'.join(miss)}"
    return True, f"表头校验通过，共 {len(cols)} 列"


def import_csv(path, file_name, operator_id):
    """导入主流程，返回统计字典"""
    batch_no = "IMP" + datetime.now().strftime("%Y%m%d%H%M%S") + uuid.uuid4().hex[:4].upper()
    batch_id = db.execute(
        "INSERT INTO import_batch(batch_no,file_name,status,operator_id) VALUES(?,?,?,?)",
        (batch_no, file_name, "导入中", operator_id))

    df = pd.read_csv(path, encoding="utf-8-sig", dtype=str, on_bad_lines="skip").fillna("")
    total = len(df)
    # 兼容非标准列名：不认识的列直接忽略
    df = df.rename(columns={c: COLUMN_MAP[c] for c in df.columns if c in COLUMN_MAP})

    # 1) 原始层：整行留档，便于回溯与重新清洗
    raw_rows = []
    for _, r in df.iterrows():
        raw_rows.append((
            batch_id,
            str(r.get("position_id", ""))[:40], str(r.get("position_name", ""))[:120],
            str(r.get("category", ""))[:60], str(r.get("big_category", ""))[:60],
            str(r.get("company_id", ""))[:40], str(r.get("company_name", ""))[:200],
            str(r.get("company_size", ""))[:40], str(r.get("industry", ""))[:200],
            str(r.get("finance_stage", ""))[:40], str(r.get("position_type", ""))[:120],
            str(r.get("city", ""))[:40], str(r.get("district", ""))[:40],
            str(r.get("salary_text", ""))[:40], str(r.get("work_year", ""))[:40],
            str(r.get("job_nature", ""))[:20], str(r.get("education", ""))[:20],
            str(r.get("detail", ""))[:8000], str(r.get("advantage", ""))[:800],
            str(r.get("publish_time", ""))[:30],
        ))
    db.executemany(
        "INSERT INTO job_raw(batch_id,position_id,position_name,category,big_category,company_id,"
        "company_name,company_size,industry,finance_stage,position_type,city,district,salary_text,"
        "work_year,job_nature,education,detail,advantage,publish_time) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", raw_rows)

    # 2) 标准层：清洗 + 质检 + 去重
    stats = clean_pipeline(df, batch_id)
    stats.update({"batch_id": batch_id, "batch_no": batch_no, "total": total})

    db.execute("UPDATE import_batch SET total_rows=?,success_rows=?,fail_rows=?,status=? "
               "WHERE batch_id=?",
               (total, stats["inserted"], stats["invalid"], "已完成", batch_id))
    write_log("招聘数据管理", "岗位数据导入",
              f"批次 {batch_no}，文件 {file_name}，共 {total} 行，入库 {stats['inserted']} 条，"
              f"重复 {stats['duplicated']} 条，异常 {stats['invalid']} 条")
    return stats


def clean_pipeline(df, batch_id=None):
    """清洗管线（对应 5 条清洗规则），可对单个批次或全量数据重跑"""
    if batch_id:
        rows = db.query("SELECT * FROM job_raw WHERE batch_id=?", (batch_id,))
    else:
        rows = db.query("SELECT * FROM job_raw")
    src = pd.DataFrame([dict(r) for r in rows])

    if src.empty:
        return {"inserted": 0, "duplicated": 0, "invalid": 0, "cleaned": 0, "salary_fixed": 0}

    # 规则 CL004：先算全局薪资分布，用于异常判定
    parsed = src["salary_text"].apply(parse_salary)
    avgs = pd.Series([(a + b) / 2 if a is not None and b is not None else None
                      for a, b in parsed])
    valid = avgs.dropna()
    q1, q3 = valid.quantile(.25), valid.quantile(.75)
    iqr = q3 - q1
    lo_fence, hi_fence = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    mu, sd = valid.mean(), valid.std()
    lo3, hi3 = mu - 3 * sd, mu + 3 * sd

    records = []
    seen = set()
    dup = invalid = cleaned = 0

    for i, r in src.iterrows():
        pid = str(r["position_id"]).strip()
        if not pid or pid in seen:
            dup += 1
            continue
        seen.add(pid)

        s_lo, s_hi = parsed.iloc[i]
        avg = round((s_lo + s_hi) / 2, 2) if s_lo is not None else None

        detail = clean_html(r["detail"])
        rec = {
            "raw_id": int(r["raw_id"]),
            "position_id": pid,
            "position_name": str(r["position_name"]).strip()[:120],
            "category": str(r["category"])[:60],
            "big_category": str(r["big_category"])[:60],
            "company_id": str(r["company_id"])[:40],
            "company_name": str(r["company_name"])[:200],
            "company_size": str(r["company_size"]) or "未知",
            "industry": str(r["industry"]) or "未知",
            "finance_stage": str(r["finance_stage"]) or "未知",
            "city": str(r["city"]).strip()[:20],
            "district": str(r["district"]).strip()[:20],
            "salary_text": str(r["salary_text"])[:40],
            "salary_min": s_lo, "salary_max": s_hi, "salary_avg": avg,
            "work_year": str(r["work_year"]) or "不限",
            "edu_level": normalize_edu(r["education"]),
            "job_nature": str(r["job_nature"]) or "全职",
            "detail_clean": detail,
            "publish_time": str(r["publish_time"])[:30],
        }
        flags = []
        if avg is None:
            flags.append("薪资无法解析")
            invalid += 1
        else:
            if avg < lo_fence or avg > hi_fence:
                if avg < lo3 or avg > hi3:
                    flags.append("薪资异常")
        if rec["industry"] == "未知":
            flags.append("行业缺失")
        if not rec["district"]:
            flags.append("区县缺失")
        if len(detail) < 20:
            flags.append("描述过短")
        if flags:
            cleaned += 1

        rec["quality_flag"] = ",".join(flags)
        # 只有薪资类问题才进人工修正流程：行业/区县缺失属于非关键字段，
        # 留在 quality_flag 里做质量统计即可，否则待修正队列会长到没法演示
        if "薪资无法解析" in flags:
            rec["data_status"] = "异常"
        elif "薪资异常" in flags:
            rec["data_status"] = "待修正"
        else:
            rec["data_status"] = "正常"
        records.append(rec)

    # UPSERT：重复导入时更新已有记录，但不动人工修正过的行
    sql = (
        "INSERT INTO job_info(raw_id,position_id,position_name,category,big_category,"
        "company_id,company_name,company_size,industry,finance_stage,city,district,salary_text,"
        "salary_min,salary_max,salary_avg,work_year,edu_level,job_nature,detail_clean,"
        "data_status,quality_flag,publish_time) "
        "VALUES(:raw_id,:position_id,:position_name,:category,:big_category,:company_id,"
        ":company_name,:company_size,:industry,:finance_stage,:city,:district,:salary_text,"
        ":salary_min,:salary_max,:salary_avg,:work_year,:edu_level,:job_nature,:detail_clean,"
        ":data_status,:quality_flag,:publish_time) "
        "ON CONFLICT(position_id) DO UPDATE SET "
        "salary_min=excluded.salary_min,salary_max=excluded.salary_max,salary_avg=excluded.salary_avg,"
        "work_year=excluded.work_year,edu_level=excluded.edu_level,industry=excluded.industry,"
        "city=excluded.city,district=excluded.district,detail_clean=excluded.detail_clean,"
        "data_status=excluded.data_status,quality_flag=excluded.quality_flag "
        "WHERE job_info.data_status <> '已修正'")
    db.executemany(sql, records)

    # INSERT OR IGNORE 会跳过已存在的 position_id，单独统计实际入库数
    inserted = db.query("SELECT COUNT(*) FROM job_info")[0][0]
    return {"inserted": len(records), "total_in_db": inserted, "duplicated": dup,
            "invalid": invalid, "cleaned": cleaned,
            "salary_fixed": int(valid.shape[0]),
            "fence": [max(0.0, round(float(lo_fence), 2)), round(float(hi_fence), 2)]}


# ----------------------------------------------------------------------
# 异常修正：只保留两个真正需要人工处理的入口
# ----------------------------------------------------------------------
def _recheck_and_save(row, operator_id, action):
    """按当前字段值重算质检标记与状态，再落库"""
    flags = []
    if row["salary_avg"] is None:
        flags.append("薪资无法解析")
    if not row["industry"] or row["industry"] == "未知":
        flags.append("行业缺失")
    if not row["district"]:
        flags.append("区县缺失")
    if len(row["detail_clean"] or "") < 20:
        flags.append("描述过短")

    # 只有薪资问题还会让记录留在待修正，其余问题只做标记
    status = "待修正" if "薪资无法解析" in flags else "已修正"
    db.execute(
        "UPDATE job_info SET salary_min=?,salary_max=?,salary_avg=?,industry=?,"
        "data_status=?,quality_flag=? WHERE job_id=?",
        (row["salary_min"], row["salary_max"], row["salary_avg"], row["industry"],
         status, ",".join(flags), row["job_id"]))
    write_log("招聘数据管理", "异常数据修正",
              f"岗位 {row['position_id']} {action}")
    return status


def fix_salary(job_id, lo, hi, operator_id):
    """修正薪资区间：校验数值、重算均值、重新质检"""
    row = dict(db.query("SELECT * FROM job_info WHERE job_id=?", (job_id,), one=True) or {})
    if not row:
        raise ValueError("记录不存在")
    try:
        lo_f, hi_f = float(lo), float(hi)
    except (TypeError, ValueError):
        raise ValueError("薪资必须填数字，单位是 k")
    if lo_f > hi_f:
        lo_f, hi_f = hi_f, lo_f
    if lo_f < 0 or hi_f > 1000:
        raise ValueError("薪资需在 0 ~ 1000k 之间")

    row["salary_min"], row["salary_max"] = lo_f, hi_f
    row["salary_avg"] = round((lo_f + hi_f) / 2, 2)
    return _recheck_and_save(row, operator_id, f"薪资修正为 {lo_f}~{hi_f}k")


def fix_industry(job_id, industry, operator_id):
    """补充缺失的行业字段"""
    row = dict(db.query("SELECT * FROM job_info WHERE job_id=?", (job_id,), one=True) or {})
    if not row:
        raise ValueError("记录不存在")
    val = (industry or "").strip()
    if not val:
        raise ValueError("行业不能为空")
    row["industry"] = val
    return _recheck_and_save(row, operator_id, f"行业补填为「{val}」")


def save_upload(file_storage):
    """把上传文件落盘，返回本地路径"""
    name = os.path.basename(file_storage.filename)
    safe = f"{datetime.now().strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:6]}_{name}"
    path = os.path.join(UPLOAD_DIR, safe)
    file_storage.save(path)
    return path, safe
