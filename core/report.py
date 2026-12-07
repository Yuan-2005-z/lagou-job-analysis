# -*- coding: utf-8 -*-
"""统计报表与日志：趋势聚合、报表导出、操作日志查询"""
import csv
import os
from datetime import datetime

import db
from config import EXPORT_DIR
from core.auth import write_log


def trend_by_day(limit=60):
    rows = db.query(
        "SELECT substr(publish_time,1,10) AS d, COUNT(*) AS cnt, "
        "AVG(salary_avg) AS avg_sal FROM job_info "
        "WHERE publish_time <> '' GROUP BY d ORDER BY d DESC LIMIT ?", (limit,))
    return [{"date": r["d"], "count": r["cnt"],
             "avg": round(r["avg_sal"], 2) if r["avg_sal"] else None} for r in reversed(rows)]


def trend_by_dim(dim, top_n=12):
    """维度趋势：城市 / 大类 / 学历 / 经验，输出数量与平均薪资双指标"""
    allowed = {"city", "big_category", "edu_level", "work_year", "company_size", "industry"}
    if dim not in allowed:
        raise ValueError("不支持的统计维度")
    rows = db.query(
        f"SELECT {dim} AS k, COUNT(*) AS cnt, AVG(salary_avg) AS avg_sal "
        f"FROM job_info WHERE {dim} IS NOT NULL AND {dim} <> '' "
        f"GROUP BY {dim} ORDER BY cnt DESC LIMIT ?", (top_n,))
    return [{"name": r["k"], "count": r["cnt"],
             "avg": round(r["avg_sal"], 2) if r["avg_sal"] else None} for r in rows]


def overview():
    """首页概览：数据规模与质量指标"""
    total = db.query("SELECT COUNT(*) FROM job_info", one=True)[0]
    abnormal = db.query("SELECT COUNT(*) FROM job_info WHERE data_status<>'正常'", one=True)[0]
    city_n = db.query("SELECT COUNT(DISTINCT city) FROM job_info", one=True)[0]
    avg = db.query("SELECT AVG(salary_avg) FROM job_info", one=True)[0]
    pending_a = db.query("SELECT COUNT(*) FROM analysis_result WHERE audit_status='待审核'",
                         one=True)[0]
    pending_p = db.query("SELECT COUNT(*) FROM salary_prediction WHERE audit_status='待审核'",
                         one=True)[0]
    batch_n = db.query("SELECT COUNT(*) FROM import_batch", one=True)[0]
    return {
        "total": total, "abnormal": abnormal, "city_n": city_n,
        "avg_salary": round(avg, 2) if avg else 0,
        "pending_analysis": pending_a, "pending_predict": pending_p, "batch_n": batch_n,
    }


# ----------------------------------------------------------------------
# 导出
# ----------------------------------------------------------------------
def _write_csv(filename, header, rows):
    path = os.path.join(EXPORT_DIR, filename)
    # utf-8-sig：带 BOM，Excel 直接双击打开不乱码
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    return path


def export_jobs(filters, operator_id):
    from core.analysis import build_where
    where, args = build_where(filters)
    rows = db.query(
        f"SELECT position_name,company_name,city,district,salary_text,salary_avg,"
        f"work_year,edu_level,big_category,company_size,industry,data_status,publish_time "
        f"FROM job_info WHERE {where} ORDER BY salary_avg DESC", args)
    header = ["岗位名称", "公司", "城市", "区县", "薪资原文", "平均月薪(k)", "工作经验",
              "学历", "岗位大类", "公司规模", "行业", "数据状态", "发布时间"]
    fname = f"岗位明细_{datetime.now().strftime('%Y%m%d%H%M%S')}.csv"
    path = _write_csv(fname, header, [list(r) for r in rows])
    db.execute("INSERT INTO report_export(report_type,file_name,row_count,operator_id) "
               "VALUES('岗位明细',?,?,?)", (fname, len(rows), operator_id))
    write_log("统计报表与日志管理", "统计报表导出", f"导出岗位明细 {len(rows)} 行 -> {fname}")
    return path, fname, len(rows)


def export_trend(operator_id):
    rows = db.query(
        "SELECT city, COUNT(*) cnt, ROUND(AVG(salary_avg),2) avg_sal, "
        "ROUND(MAX(salary_avg),2) max_sal, ROUND(MIN(salary_avg),2) min_sal "
        "FROM job_info GROUP BY city ORDER BY cnt DESC")
    header = ["城市", "岗位数量", "平均月薪(k)", "最高月薪(k)", "最低月薪(k)"]
    fname = f"城市需求统计_{datetime.now().strftime('%Y%m%d%H%M%S')}.csv"
    path = _write_csv(fname, header, [list(r) for r in rows])
    db.execute("INSERT INTO report_export(report_type,file_name,row_count,operator_id) "
               "VALUES('招聘趋势统计',?,?,?)", (fname, len(rows), operator_id))
    write_log("统计报表与日志管理", "统计报表导出", f"导出城市需求统计 {len(rows)} 行 -> {fname}")
    return path, fname, len(rows)


def export_analysis(result_id, operator_id):
    import json
    r = db.query("SELECT * FROM analysis_result WHERE result_id=?", (result_id,), one=True)
    if not r:
        raise ValueError("分析结果不存在")
    data = json.loads(r["payload"])
    header = ["维度值", "岗位数量", "占比(%)", "平均月薪(k)", "月薪中位数(k)"]
    rows = [[d["dim"], d["count"], d["pct"], d["avg"], d["median"]] for d in data]
    fname = f"分析结果_{r['title'][:20]}_{datetime.now().strftime('%Y%m%d%H%M%S')}.csv"
    fname = fname.replace("/", "_").replace("\\", "_")
    path = _write_csv(fname, header, rows)
    db.execute("INSERT INTO report_export(report_type,file_name,row_count,operator_id) "
               "VALUES('分析结果',?,?,?)", (fname, len(rows), operator_id))
    write_log("统计报表与日志管理", "统计报表导出", f"导出分析结果 #{result_id} -> {fname}")
    return path, fname, len(rows)


def list_logs(page=1, per_page=20, module=None, username=None, keyword=None):
    where, args = ["1=1"], []
    if module:
        where.append("module = ?")
        args.append(module)
    if username:
        where.append("username LIKE ?")
        args.append(f"%{username}%")
    if keyword:
        where.append("(action LIKE ? OR detail LIKE ?)")
        args.extend([f"%{keyword}%", f"%{keyword}%"])
    w = " AND ".join(where)
    return db.paged(
        f"SELECT COUNT(*) FROM sys_log WHERE {w}",
        f"SELECT * FROM sys_log WHERE {w} ORDER BY log_id DESC",
        args, page, per_page)
