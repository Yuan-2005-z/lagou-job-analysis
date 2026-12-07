# -*- coding: utf-8 -*-
"""招聘数据管理：导入、查询、清洗校验、异常修正"""
import json

from flask import (Blueprint, render_template, request, redirect, url_for,
                   flash, send_from_directory, abort)

import db
from config import UPLOAD_DIR
from core.auth import login_required, perm_required, current_user, write_log
from core.etl import (import_csv, save_upload, validate_file, clean_pipeline,
                      fix_salary, fix_industry)
from core.analysis import build_where

bp = Blueprint("data", __name__, url_prefix="/data")


@bp.route("/import", methods=["GET", "POST"])
@perm_required("data:import")
def import_page():
    if request.method == "POST":
        f = request.files.get("file")
        if not f or not f.filename:
            flash("请选择要导入的 CSV 文件", "error")
            return redirect(url_for("data.import_page"))
        if not f.filename.lower().endswith(".csv"):
            flash("仅支持 CSV 格式（UTF-8 编码）", "error")
            return redirect(url_for("data.import_page"))

        path, safe_name = save_upload(f)
        ok, msg = validate_file(path)
        if not ok:
            flash(f"文件校验失败：{msg}", "error")
            return redirect(url_for("data.import_page"))

        try:
            stats = import_csv(path, f.filename, current_user()["user_id"])
        except Exception as e:
            flash(f"导入失败：{e}", "error")
            return redirect(url_for("data.import_page"))

        return render_template("data/import_result.html", stats=stats, msg=msg)

    batches = db.query(
        "SELECT b.*, u.username FROM import_batch b LEFT JOIN sys_user u ON u.user_id=b.operator_id "
        "ORDER BY b.batch_id DESC LIMIT 20")
    return render_template("data/import.html", batches=batches)


@bp.route("/list")
@perm_required("data:query")
def job_list():
    f = {
        "city": request.args.getlist("city"),
        "big_category": request.args.getlist("big_category"),
        "edu_level": request.args.getlist("edu_level"),
        "work_year": request.args.getlist("work_year"),
        "keyword": request.args.get("keyword", ""),
        "salary_min": request.args.get("salary_min", ""),
        "salary_max": request.args.get("salary_max", ""),
        "status": request.args.get("status", ""),
    }
    page = int(request.args.get("page", 1))
    per = min(100, int(request.args.get("per", 20)))
    where, args = build_where(f)
    rows, total, pages = db.paged(
        f"SELECT COUNT(*) FROM job_info WHERE {where}",
        f"SELECT * FROM job_info WHERE {where} ORDER BY job_id DESC",
        args, page, per)

    opts = {
        "city": [r[0] for r in db.query(
            "SELECT city,COUNT(*) c FROM job_info GROUP BY city ORDER BY c DESC LIMIT 15")],
        "big_category": [r[0] for r in db.query(
            "SELECT big_category,COUNT(*) c FROM job_info GROUP BY big_category ORDER BY c DESC")],
        "edu_level": [r[0] for r in db.query(
            "SELECT edu_level,COUNT(*) c FROM job_info GROUP BY edu_level ORDER BY c DESC")],
        "work_year": [r[0] for r in db.query(
            "SELECT work_year,COUNT(*) c FROM job_info GROUP BY work_year ORDER BY c DESC")],
    }
    return render_template("data/list.html", rows=rows, total=total, pages=pages,
                           page=page, per=per, f=f, opts=opts)


@bp.route("/detail/<int:job_id>")
@perm_required("data:query")
def job_detail(job_id):
    row = db.query("SELECT * FROM job_info WHERE job_id=?", (job_id,), one=True)
    if not row:
        abort(404)
    return render_template("data/detail.html", row=row)


@bp.route("/clean", methods=["GET", "POST"])
@perm_required("data:clean")
def clean_page():
    rules = db.query("SELECT * FROM clean_rule ORDER BY rule_id")
    stats = None
    if request.method == "POST":
        # 规则开关持久化后再执行管线，保证"设置即生效"
        for r in rules:
            enabled = 1 if request.form.get(f"rule_{r['rule_id']}") else 0
            db.execute("UPDATE clean_rule SET enabled=?,updated_at=datetime('now','localtime') "
                       "WHERE rule_id=?", (enabled, r["rule_id"]))
        try:
            stats = clean_pipeline(None)
        except Exception as e:
            flash(f"清洗执行失败：{e}", "error")
            return redirect(url_for("data.clean_page"))
        write_log("招聘数据管理", "数据清洗校验",
                  f"全量清洗完成，处理 {stats['inserted']} 条，异常 {stats['invalid']} 条")
        rules = db.query("SELECT * FROM clean_rule ORDER BY rule_id")

    quality = db.query(
        "SELECT data_status, COUNT(*) c FROM job_info GROUP BY data_status")
    flag_stat = db.query(
        "SELECT quality_flag, COUNT(*) c FROM job_info "
        "WHERE quality_flag <> '' GROUP BY quality_flag ORDER BY c DESC LIMIT 10")
    return render_template("data/clean.html", rules=rules, stats=stats,
                           quality=quality, flag_stat=flag_stat)


@bp.route("/abnormal")
@perm_required("data:fix")
def abnormal_list():
    status = request.args.get("status", "待修正")
    page = int(request.args.get("page", 1))
    where, args = "data_status = ?", [status]
    rows, total, pages = db.paged(
        "SELECT COUNT(*) FROM job_info WHERE " + where,
        "SELECT job_id,position_id,position_name,city,salary_text,salary_min,salary_max,"
        "salary_avg,industry,quality_flag,data_status "
        "FROM job_info WHERE " + where + " ORDER BY job_id DESC",
        args, page, 20)
    counts = {r["data_status"]: r["c"] for r in db.query(
        "SELECT data_status,COUNT(*) c FROM job_info GROUP BY data_status")}
    return render_template("data/abnormal.html", rows=rows, total=total, pages=pages,
                           page=page, status=status, counts=counts)


@bp.route("/fix", methods=["POST"])
@perm_required("data:fix")
def fix():
    """行内修正：薪资类改上下限，行业缺失补行业，一个表单一次提交"""
    job_id = int(request.form["job_id"])
    uid = current_user()["user_id"]
    try:
        if request.form.get("salary_min") not in (None, ""):
            status = fix_salary(job_id, request.form.get("salary_min"),
                                request.form.get("salary_max"), uid)
        else:
            status = fix_industry(job_id, request.form.get("industry"), uid)
    except ValueError as e:
        flash(str(e), "error")
        return redirect(request.referrer or url_for("data.abnormal_list"))
    flash(f"已保存，当前状态：{status}", "ok")
    return redirect(request.referrer or url_for("data.abnormal_list"))
