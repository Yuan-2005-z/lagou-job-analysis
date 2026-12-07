# -*- coding: utf-8 -*-
"""薪资预测：模型设置与训练、在线预测、结果审核、反馈"""
import json

from flask import (Blueprint, render_template, request, redirect, url_for,
                   flash, abort)

import db
from config import ALGOS, FEATURES
from core.auth import perm_required, current_user
from core.predict import (train_model, get_model, predict, save_prediction,
                          audit_prediction, feature_importance)
from core.analysis import add_feedback, list_feedback

bp = Blueprint("predict", __name__, url_prefix="/predict")


def _form_options():
    """预测表单的下拉候选值，取数据集中高频取值"""
    q = {
        "city": "SELECT city AS v FROM job_info GROUP BY city ORDER BY COUNT(*) DESC LIMIT 15",
        "edu_level": "SELECT edu_level AS v FROM job_info GROUP BY edu_level ORDER BY COUNT(*) DESC",
        "work_year": "SELECT work_year AS v FROM job_info GROUP BY work_year ORDER BY COUNT(*) DESC",
        "big_category": "SELECT big_category AS v FROM job_info GROUP BY big_category ORDER BY COUNT(*) DESC",
        "category": "SELECT category AS v FROM job_info WHERE category<>'' GROUP BY category ORDER BY COUNT(*) DESC LIMIT 30",
        "company_size": "SELECT company_size AS v FROM job_info GROUP BY company_size ORDER BY COUNT(*) DESC",
        "industry": "SELECT industry AS v FROM job_info GROUP BY industry ORDER BY COUNT(*) DESC LIMIT 25",
        "finance_stage": "SELECT finance_stage AS v FROM job_info GROUP BY finance_stage ORDER BY COUNT(*) DESC",
    }
    return {k: [r["v"] for r in db.query(sql) if r["v"]] for k, sql in q.items()}


@bp.route("/models")
@perm_required("predict:model")
def models():
    rows = db.query(
        "SELECT m.*, u.username FROM salary_model m LEFT JOIN sys_user u ON u.user_id=m.creator_id "
        "ORDER BY m.model_id DESC")
    return render_template("predict/models.html", rows=rows, algos=ALGOS, features=FEATURES)


@bp.route("/train", methods=["POST"])
@perm_required("predict:model")
def train():
    name = (request.form.get("model_name") or "").strip()
    algo = request.form.get("algo", "RandomForest")
    ratio = float(request.form.get("train_ratio", 0.8))
    feats = request.form.getlist("features")

    if not name:
        flash("请填写模型名称", "error")
        return redirect(url_for("predict.models"))
    if algo not in ALGOS:
        flash("算法不在支持范围内", "error")
        return redirect(url_for("predict.models"))
    if not (0.5 <= ratio <= 0.95):
        flash("训练集比例需在 0.5 ~ 0.95 之间", "error")
        return redirect(url_for("predict.models"))

    # 超参数从表单按算法默认键逐个收集，空值回落到默认
    params = {}
    for k, v in ALGOS[algo]["default"].items():
        raw = request.form.get(f"p_{k}")
        if raw not in (None, ""):
            params[k] = type(v)(raw) if not isinstance(v, bool) else bool(int(raw))

    try:
        res = train_model(name, algo, params, ratio, feats or None,
                          current_user()["user_id"])
    except Exception as e:
        flash(f"训练失败：{e}", "error")
        return redirect(url_for("predict.models"))

    flash(f"模型训练完成：R²={res['r2']}，MAE={res['mae']}k，耗时 {res['elapsed']}s", "ok")
    return redirect(url_for("predict.models"))


@bp.route("/run", methods=["GET", "POST"])
@perm_required("predict:run")
def run():
    model = get_model(int(request.args.get("model_id")) if request.args.get("model_id") else None)
    models_list = db.query("SELECT * FROM salary_model ORDER BY model_id DESC")
    result = None

    if request.method == "POST":
        mid = int(request.form["model_id"])
        model = get_model(mid)
        if not model:
            flash("请先训练或选择一个可用模型", "error")
            return redirect(url_for("predict.run"))

        payload = {k: request.form.get(k, "") for k in FEATURES}
        try:
            val, rng = predict(model, payload)
        except Exception as e:
            flash(f"预测失败：{e}", "error")
            return redirect(url_for("predict.run", model_id=mid))

        pid = save_prediction(mid, payload, val, rng, current_user()["user_id"])
        result = {"pred_id": pid, "value": val, "range": rng, "payload": payload,
                  "model": model}
        return render_template("predict/run.html", models=models_list, model=model,
                               result=result, opts=_form_options(), features=FEATURES,
                               form={k: payload[k] for k in FEATURES})

    return render_template("predict/run.html", models=models_list, model=model,
                           result=None, opts=_form_options(), features=FEATURES, form={})


@bp.route("/records")
@perm_required("predict:run")
def records():
    status = request.args.get("status", "")
    page = int(request.args.get("page", 1))
    where, args = ["1=1"], []
    if status:
        where.append("p.audit_status=?")
        args.append(status)
    w = " AND ".join(where)
    rows, total, pages = db.paged(
        f"SELECT COUNT(*) FROM salary_prediction p WHERE {w}",
        f"SELECT p.*, m.model_name, m.algo, u.username FROM salary_prediction p "
        f"LEFT JOIN salary_model m ON m.model_id=p.model_id "
        f"LEFT JOIN sys_user u ON u.user_id=p.creator_id WHERE {w} "
        f"ORDER BY p.pred_id DESC", args, page, 20)

    # 每条记录的输入条件展开成可直接展示的短句
    data = []
    for r in rows:
        d = dict(r)
        try:
            inp = json.loads(r["input_json"] or "{}")
        except Exception:
            inp = {}
        d["input_text"] = " / ".join(str(v) for v in inp.values() if v)
        d["input"] = inp
        data.append(d)
    return render_template("predict/records.html", rows=data, total=total, pages=pages,
                           page=page, status=status)


@bp.route("/audit", methods=["POST"])
@perm_required("predict:audit")
def audit():
    pid = int(request.form["pred_id"])
    status = request.form["status"]
    remark = (request.form.get("remark") or "").strip()
    try:
        audit_prediction(pid, status, remark, current_user()["user_id"])
    except ValueError as e:
        flash(str(e), "error")
        return redirect(request.referrer)
    flash(f"审核完成：{status}", "ok")
    return redirect(request.referrer or url_for("predict.records"))


@bp.route("/feedback", methods=["POST"])
@perm_required("predict:feedback")
def feedback():
    pid = int(request.form["pred_id"])
    content = (request.form.get("content") or "").strip()
    rating = int(request.form.get("rating", 5))
    if not content:
        flash("反馈内容不能为空", "error")
        return redirect(request.referrer)
    add_feedback("predict", pid, content, rating, current_user()["user_id"])
    flash("反馈已提交", "ok")
    return redirect(request.referrer or url_for("predict.records"))


@bp.route("/importance/<int:model_id>")
@perm_required("predict:model")
def importance(model_id):
    m = get_model(model_id)
    if not m:
        abort(404)
    imp = feature_importance(m)
    return render_template("predict/importance.html", m=m, imp=imp)
