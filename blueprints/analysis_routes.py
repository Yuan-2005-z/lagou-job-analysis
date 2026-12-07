# -*- coding: utf-8 -*-
"""岗位需求分析：规则设置、特征筛选、结果记录、审核、反馈"""
import json

from flask import (Blueprint, render_template, request, redirect, url_for,
                   flash, abort)

import db
from core.auth import login_required, perm_required, current_user, has_perm, write_log
from core.analysis import (DIM_FIELDS, METRICS, run_analysis, save_rule, save_result,
                           audit_result, add_feedback, list_feedback, filter_jobs)

bp = Blueprint("analysis", __name__, url_prefix="/analysis")


def _filters_from_form(form):
    f = {}
    for k in ("city", "big_category", "category", "edu_level", "work_year",
              "company_size", "industry", "finance_stage"):
        vals = form.getlist(k)
        if vals:
            f[k] = vals
    for k in ("salary_min", "salary_max"):
        if form.get(k):
            f[k] = form.get(k)
    if form.get("keyword"):
        f["keyword"] = form.get("keyword").strip()
    return f


@bp.route("/rules", methods=["GET", "POST"])
@perm_required("analysis:rule")
def rules():
    if request.method == "POST":
        name = (request.form.get("rule_name") or "").strip()
        dim = request.form.get("dim_field")
        metric = request.form.get("metric", "count")
        top_n = int(request.form.get("top_n", 10))
        filters = _filters_from_form(request.form)
        if not name:
            flash("请填写规则名称", "error")
            return redirect(url_for("analysis.rules"))
        if dim not in DIM_FIELDS:
            flash("分析维度不合法", "error")
            return redirect(url_for("analysis.rules"))
        rid = save_rule(name, dim, metric, filters, top_n, current_user()["user_id"])
        flash("分析规则已保存，可直接执行", "ok")
        return redirect(url_for("analysis.run", rule_id=rid))

    rows = db.query(
        "SELECT r.*, u.username FROM analysis_rule r LEFT JOIN sys_user u ON u.user_id=r.creator_id "
        "ORDER BY r.rule_id DESC LIMIT 50")
    opts = _dim_options()
    return render_template("analysis/rules.html", rows=rows, dims=DIM_FIELDS,
                           metrics=METRICS, opts=opts)


def _dim_options():
    """各维度可选值，供规则与筛选表单渲染下拉框"""
    q = {
        # 城市有 179 个，按岗位数倒序排，常用城市落在前面，免得每次都要滚很久
        "city": "SELECT city AS v FROM job_info GROUP BY city ORDER BY COUNT(*) DESC",
        "big_category": "SELECT big_category AS v FROM job_info GROUP BY big_category ORDER BY COUNT(*) DESC",
        "edu_level": "SELECT DISTINCT edu_level AS v FROM job_info ORDER BY edu_level",
        "work_year": "SELECT DISTINCT work_year AS v FROM job_info ORDER BY work_year",
        "company_size": "SELECT DISTINCT company_size AS v FROM job_info ORDER BY company_size",
        "finance_stage": "SELECT DISTINCT finance_stage AS v FROM job_info ORDER BY finance_stage",
        "industry": "SELECT industry AS v FROM job_info GROUP BY industry ORDER BY COUNT(*) DESC LIMIT 20",
    }
    return {k: [r["v"] for r in db.query(sql) if r["v"]] for k, sql in q.items()}


@bp.route("/run/<int:rule_id>")
@perm_required("analysis:rule")
def run(rule_id):
    rule = db.query("SELECT * FROM analysis_rule WHERE rule_id=?", (rule_id,), one=True)
    if not rule:
        abort(404)
    filters = json.loads(rule["filters"] or "{}")
    payload, summary = run_analysis(rule["dim_field"], rule["metric"], filters, rule["top_n"])
    return render_template("analysis/run.html", rule=rule, payload=payload, summary=summary,
                           dims=DIM_FIELDS, metrics=METRICS)


@bp.route("/run-adhoc", methods=["POST"])
@perm_required("analysis:filter")
def run_adhoc():
    """特征筛选页直接出结果，不落规则库"""
    dim = request.form.get("dim_field", "city")
    metric = request.form.get("metric", "count")
    top_n = int(request.form.get("top_n", 10))
    filters = _filters_from_form(request.form)
    payload, summary = run_analysis(dim, metric, filters, top_n)
    fake_rule = {"rule_id": 0, "rule_name": "即时分析", "dim_field": dim,
                 "metric": metric, "top_n": top_n, "filters": json.dumps(filters, ensure_ascii=False)}
    return render_template("analysis/run.html", rule=fake_rule, payload=payload,
                           summary=summary, dims=DIM_FIELDS, metrics=METRICS)


@bp.route("/filter")
@perm_required("analysis:filter")
def filter_page():
    f = {
        "city": request.args.getlist("city"),
        "big_category": request.args.getlist("big_category"),
        "edu_level": request.args.getlist("edu_level"),
        "work_year": request.args.getlist("work_year"),
        "keyword": request.args.get("keyword", ""),
        "salary_min": request.args.get("salary_min", ""),
        "salary_max": request.args.get("salary_max", ""),
    }
    page = int(request.args.get("page", 1))
    rows, total, pages = filter_jobs(f, page, 20)
    return render_template("analysis/filter.html", rows=rows, total=total, pages=pages,
                           page=page, f=f, opts=_dim_options(), dims=DIM_FIELDS,
                           metrics=METRICS)


@bp.route("/save-result", methods=["POST"])
@perm_required("analysis:record")
def save():
    """把本次分析结果存档，进入待审核队列"""
    title = (request.form.get("title") or "").strip()
    dim = request.form.get("dim_field")
    metric = request.form.get("metric")
    filters = json.loads(request.form.get("filters") or "{}")
    top_n = int(request.form.get("top_n", 10))
    rule_id = int(request.form.get("rule_id") or 0) or None
    if not title:
        flash("请填写结果标题", "error")
        return redirect(request.referrer or url_for("analysis.rules"))

    payload, summary = run_analysis(dim, metric, filters, top_n)
    rid = save_result(rule_id, title, dim, metric, filters, payload, summary,
                      current_user()["user_id"])
    flash("分析结果已记录，等待审核", "ok")
    return redirect(url_for("analysis.result_detail", result_id=rid))


@bp.route("/results")
@perm_required("analysis:filter")
def results():
    status = request.args.get("status", "")
    page = int(request.args.get("page", 1))
    where, args = ["1=1"], []
    if status:
        where.append("a.audit_status=?")
        args.append(status)
    w = " AND ".join(where)
    rows, total, pages = db.paged(
        f"SELECT COUNT(*) FROM analysis_result a WHERE {w}",
        f"SELECT a.*, u.username FROM analysis_result a "
        f"LEFT JOIN sys_user u ON u.user_id=a.creator_id WHERE {w} "
        f"ORDER BY a.result_id DESC", args, page, 20)
    return render_template("analysis/results.html", rows=rows, total=total,
                           pages=pages, page=page, status=status,
                           dims=DIM_FIELDS, metrics=METRICS)


@bp.route("/result/<int:result_id>")
@perm_required("analysis:filter")
def result_detail(result_id):
    row = db.query(
        "SELECT a.*, u.username, au.real_name AS auditor_name FROM analysis_result a "
        "LEFT JOIN sys_user u ON u.user_id=a.creator_id "
        "LEFT JOIN sys_user au ON au.user_id=a.auditor_id WHERE a.result_id=?",
        (result_id,), one=True)
    if not row:
        abort(404)
    payload = json.loads(row["payload"] or "[]")
    filters = json.loads(row["filters"] or "{}")
    fbs = list_feedback("analysis", result_id)
    return render_template("analysis/result_detail.html", row=row, payload=payload,
                           filters=filters, fbs=fbs, dims=DIM_FIELDS, metrics=METRICS)


@bp.route("/audit", methods=["POST"])
@perm_required("analysis:audit")
def audit():
    rid = int(request.form["result_id"])
    status = request.form["status"]
    remark = (request.form.get("remark") or "").strip()
    try:
        audit_result(rid, status, remark, current_user()["user_id"])
    except ValueError as e:
        flash(str(e), "error")
        return redirect(request.referrer)
    flash(f"审核完成：{status}", "ok")
    return redirect(url_for("analysis.result_detail", result_id=rid))


@bp.route("/feedback", methods=["POST"])
@perm_required("analysis:feedback")
def feedback():
    rid = int(request.form["result_id"])
    content = (request.form.get("content") or "").strip()
    rating = int(request.form.get("rating", 5))
    if not content:
        flash("反馈内容不能为空", "error")
        return redirect(request.referrer)
    add_feedback("analysis", rid, content, rating, current_user()["user_id"])
    flash("反馈已提交", "ok")
    return redirect(url_for("analysis.result_detail", result_id=rid))
