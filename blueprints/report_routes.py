# -*- coding: utf-8 -*-
"""统计报表与日志管理：趋势统计、报表导出、操作日志"""
import os

from flask import (Blueprint, render_template, request, redirect, url_for,
                   flash, send_from_directory, abort)

import db
from config import EXPORT_DIR
from core.auth import perm_required, current_user
from core.report import (trend_by_day, trend_by_dim, export_jobs, export_trend,
                         export_analysis, list_logs, overview)

bp = Blueprint("report", __name__, url_prefix="/report")


@bp.route("/trend")
@perm_required("report:trend")
def trend():
    dim = request.args.get("dim", "city")
    if dim not in ("city", "big_category", "edu_level", "work_year", "company_size"):
        dim = "city"
    data = trend_by_dim(dim, 12)
    days = trend_by_day(30)
    exports = db.query("SELECT * FROM report_export ORDER BY export_id DESC LIMIT 8")
    return render_template("report/trend.html", dim=dim, data=data, days=days,
                           exports=exports, ov=overview())


@bp.route("/export", methods=["POST"])
@perm_required("report:export")
def do_export():
    kind = request.form.get("kind", "jobs")
    uid = current_user()["user_id"]
    try:
        if kind == "trend":
            path, fname, n = export_trend(uid)
        elif kind == "analysis":
            path, fname, n = export_analysis(int(request.form["result_id"]), uid)
        else:
            f = {
                "city": request.form.getlist("city"),
                "big_category": request.form.getlist("big_category"),
                "edu_level": request.form.getlist("edu_level"),
                "keyword": request.form.get("keyword", ""),
            }
            path, fname, n = export_jobs(f, uid)
    except Exception as e:
        flash(f"导出失败：{e}", "error")
        return redirect(request.referrer or url_for("report.trend"))
    flash(f"导出成功：{fname}（{n} 行）", "ok")
    return redirect(url_for("report.download", filename=fname))


@bp.route("/download/<path:filename>")
@perm_required("report:export")
def download(filename):
    # 只允许下载 exports 目录下的文件，防止路径穿越
    safe = os.path.basename(filename)
    path = os.path.join(EXPORT_DIR, safe)
    if not os.path.exists(path):
        abort(404)
    return send_from_directory(EXPORT_DIR, safe, as_attachment=True)


@bp.route("/logs")
@perm_required("log:view")
def logs():
    page = int(request.args.get("page", 1))
    module = request.args.get("module", "")
    username = request.args.get("username", "")
    keyword = request.args.get("keyword", "")
    rows, total, pages = list_logs(page, 20, module or None, username or None, keyword or None)
    modules = [r[0] for r in db.query("SELECT DISTINCT module FROM sys_log ORDER BY module")]
    return render_template("report/logs.html", rows=rows, total=total, pages=pages,
                           page=page, module=module, username=username,
                           keyword=keyword, modules=modules)
