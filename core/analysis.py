# -*- coding: utf-8 -*-
"""岗位需求分析：特征筛选、规则聚合、结果留档、审核与反馈"""
import json

import db
from core.auth import write_log

# 允许作为分析维度的字段（白名单，避免拼接 SQL 注入）
DIM_FIELDS = {
    "city": "城市",
    "big_category": "岗位大类",
    "category": "岗位子类",
    "edu_level": "学历要求",
    "work_year": "工作经验",
    "company_size": "公司规模",
    "industry": "行业领域",
    "finance_stage": "融资阶段",
    "salary_band": "薪资区间",
}

METRICS = {
    "count": "岗位数量",
    "avg_salary": "平均月薪(k)",
    "median_salary": "月薪中位数(k)",
}

SALARY_BANDS = [
    ("0-10k", 0, 10), ("10-15k", 10, 15), ("15-20k", 15, 20),
    ("20-30k", 20, 30), ("30-50k", 30, 50), ("50k以上", 50, 9999),
]


def build_where(filters):
    """把筛选条件翻译成 WHERE 子句与参数，只走参数化查询"""
    where, args = ["1=1"], []
    if not filters:
        return " AND ".join(where), args

    for f in ("city", "big_category", "category", "edu_level", "work_year",
              "company_size", "industry", "finance_stage"):
        vals = filters.get(f)
        if vals:
            if isinstance(vals, str):
                vals = [vals]
            # 下拉框的「全部」选项 value 是空串，必须剔除；
            # 否则会拼出 city IN ('')，任何记录都匹配不上
            vals = [v for v in vals if v not in (None, "")]
            if vals:
                where.append(f"{f} IN ({','.join('?' * len(vals))})")
                args.extend(vals)

    if filters.get("salary_min") not in (None, ""):
        where.append("salary_avg >= ?")
        args.append(float(filters["salary_min"]))
    if filters.get("salary_max") not in (None, ""):
        where.append("salary_avg <= ?")
        args.append(float(filters["salary_max"]))

    kw = (filters.get("keyword") or "").strip()
    if kw:
        where.append("(position_name LIKE ? OR detail_clean LIKE ?)")
        args.extend([f"%{kw}%", f"%{kw}%"])

    if filters.get("status"):
        where.append("data_status = ?")
        args.append(filters["status"])

    return " AND ".join(where), args


def filter_jobs(filters, page=1, per_page=20, order="salary_avg DESC"):
    """岗位特征筛选：多条件 + 关键词 + 薪资区间，返回分页结果"""
    where, args = build_where(filters)
    sql_count = f"SELECT COUNT(*) FROM job_info WHERE {where}"
    sql_rows = (f"SELECT job_id,position_id,position_name,company_name,city,district,"
                f"salary_text,salary_avg,work_year,edu_level,big_category,data_status "
                f"FROM job_info WHERE {where} ORDER BY {order}")
    return db.paged(sql_count, sql_rows, args, page, per_page)


def run_analysis(dim_field, metric="count", filters=None, top_n=10):
    """按维度聚合，返回 (payload, summary)"""
    if dim_field not in DIM_FIELDS:
        raise ValueError("不支持的维度字段")
    if metric not in METRICS:
        raise ValueError("不支持的统计指标")

    where, args = build_where(filters)

    if dim_field == "salary_band":
        # 薪资分档需要 CASE WHEN 映射，单独处理
        case = "CASE " + " ".join(
            f"WHEN salary_avg >= {lo} AND salary_avg < {hi} THEN '{name}'"
            for name, lo, hi in SALARY_BANDS) + " END"
        group_expr = case
    else:
        group_expr = dim_field

    # count 按数量排序，avg 按均值排序；中位数在 Python 侧算完再重排
    order = "cnt DESC" if metric == "count" else "avg_sal DESC"
    sql = (f"SELECT {group_expr} AS dim_val, COUNT(*) AS cnt, "
           f"AVG(salary_avg) AS avg_sal, "
           f"GROUP_CONCAT(salary_avg) AS raw_sal "
           f"FROM job_info WHERE {where} AND {group_expr} IS NOT NULL "
           f"GROUP BY {group_expr} ORDER BY {order} LIMIT {int(top_n) * 3 if metric == 'median_salary' else int(top_n)}")
    rows = db.query(sql, args)

    payload = []
    for r in rows:
        vals = [float(x) for x in (r["raw_sal"] or "").split(",") if x]
        vals.sort()
        med = 0.0
        if vals:
            n = len(vals)
            med = vals[n // 2] if n % 2 else round((vals[n // 2 - 1] + vals[n // 2]) / 2, 2)
        payload.append({
            "dim": r["dim_val"],
            "count": r["cnt"],
            "avg": round(r["avg_sal"], 2) if r["avg_sal"] is not None else None,
            "median": med,
            "pct": None,
        })

    total = sum(p["count"] for p in payload) or 1
    for p in payload:
        p["pct"] = round(p["count"] / total * 100, 2)

    if metric == "median_salary":
        payload.sort(key=lambda x: x["median"], reverse=True)
        payload = payload[:int(top_n)]

    if not payload:
        return [], "筛选条件下没有匹配数据，请放宽条件后重试。"

    first = payload[0]
    summary = (f"按「{DIM_FIELDS[dim_field]}」统计，共覆盖 {total} 条岗位。"
               f"排名第一的是「{first['dim']}」，{first['count']} 条，占比 {first['pct']}%")
    if metric != "count" and first["avg"] is not None:
        summary += f"，平均月薪 {first['avg']}k"
    summary += "。"
    if len(payload) >= 2:
        second = payload[1]
        summary += f"第二名「{second['dim']}」{second['count']} 条，占比 {second['pct']}%。"

    # 分组数少于 N 时说明原因，避免被误认为系统漏数据
    if len(payload) < int(top_n):
        summary += (f"当前筛选条件下该维度只有 {len(payload)} 个取值，不足前 {top_n} 项，属正常情况。")

    return payload, summary


def save_rule(name, dim_field, metric, filters, top_n, creator_id):
    rid = db.execute(
        "INSERT INTO analysis_rule(rule_name,dim_field,metric,filters,top_n,creator_id) "
        "VALUES(?,?,?,?,?,?)",
        (name, dim_field, metric, json.dumps(filters, ensure_ascii=False), top_n, creator_id))
    write_log("岗位需求分析", "分析规则设置", f"新建规则《{name}》，维度 {dim_field}，指标 {metric}")
    return rid


def save_result(rule_id, title, dim_field, metric, filters, payload, summary, creator_id):
    """分析结果记录：把当次聚合快照写入库，供审核与回溯"""
    rid = db.execute(
        "INSERT INTO analysis_result(rule_id,title,dim_field,metric,filters,payload,summary,"
        "audit_status,creator_id) VALUES(?,?,?,?,?,?,?,'待审核',?)",
        (rule_id, title, dim_field, metric,
         json.dumps(filters, ensure_ascii=False),
         json.dumps(payload, ensure_ascii=False), summary, creator_id))
    write_log("岗位需求分析", "分析结果记录", f"生成分析结果《{title}》，待审核")
    return rid


def audit_result(result_id, status, remark, auditor_id):
    if status not in ("已通过", "已驳回"):
        raise ValueError("审核状态只能是已通过或已驳回")
    db.execute(
        "UPDATE analysis_result SET audit_status=?,auditor_id=?,"
        "audit_time=datetime('now','localtime'),audit_remark=? WHERE result_id=?",
        (status, auditor_id, remark, result_id))
    row = db.query("SELECT title FROM analysis_result WHERE result_id=?", (result_id,), one=True)
    write_log("岗位需求分析", "分析结果审核", f"《{row['title']}》审核结论：{status}，意见：{remark}")


def add_feedback(target_type, target_id, content, rating, user_id):
    db.execute("INSERT INTO biz_feedback(target_type,target_id,content,rating,user_id) "
               "VALUES(?,?,?,?,?)", (target_type, target_id, content, rating, user_id))
    write_log("岗位需求分析" if target_type == "analysis" else "薪资预测",
              "分析结果反馈" if target_type == "analysis" else "预测结果反馈",
              f"对象 {target_type}#{target_id}：{content[:60]}")


def list_feedback(target_type, target_id):
    return db.query(
        "SELECT f.*, u.real_name, u.username FROM biz_feedback f "
        "LEFT JOIN sys_user u ON u.user_id=f.user_id "
        "WHERE f.target_type=? AND f.target_id=? ORDER BY f.fb_id DESC",
        (target_type, target_id))
