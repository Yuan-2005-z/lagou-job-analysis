# -*- coding: utf-8 -*-
"""用户信息管理：注册、登录、注销；首页看板"""
from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from werkzeug.security import check_password_hash, generate_password_hash

import db
from core.auth import (current_user, login_user, login_required, write_log, has_perm)
from core.report import overview

bp = Blueprint("auth", __name__)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""
        row = db.query(
            "SELECT u.*, r.role_code, r.role_name FROM sys_user u "
            "JOIN sys_role r ON r.role_id=u.role_id WHERE u.username=?", (username,), one=True)
        if not row or not check_password_hash(row["password_hash"], password):
            flash("用户名或密码错误", "error")
            return render_template("auth/login.html", username=username)
        if row["status"] == 0:
            flash("该账号已被停用，请联系管理员", "error")
            return render_template("auth/login.html", username=username)
        if row["status"] == 2:
            flash("该账号已注销，如需使用请重新注册", "error")
            return render_template("auth/login.html", username=username)

        login_user(row)
        write_log("用户信息管理", "账号登录", f"用户 {username} 登录成功")
        nxt = request.args.get("next")
        return redirect(nxt if nxt and nxt.startswith("/") else url_for("auth.dashboard"))

    return render_template("auth/login.html", username="")


@bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        f = request.form
        username = (f.get("username") or "").strip()
        pwd = f.get("password") or ""
        pwd2 = f.get("password2") or ""
        real_name = (f.get("real_name") or "").strip()
        email = (f.get("email") or "").strip()
        phone = (f.get("phone") or "").strip()

        err = None
        if not (3 <= len(username) <= 20):
            err = "用户名长度需为 3-20 位"
        elif not username.replace("_", "").isalnum():
            err = "用户名只能包含字母、数字、下划线"
        elif len(pwd) < 6:
            err = "密码至少 6 位"
        elif pwd != pwd2:
            err = "两次输入的密码不一致"
        elif db.query("SELECT 1 FROM sys_user WHERE username=?", (username,), one=True):
            err = "该用户名已被注册"
        if err:
            flash(err, "error")
            return render_template("auth/register.html", form=f)

        role = db.query("SELECT role_id FROM sys_role WHERE role_code='user'", one=True)
        uid = db.execute(
            "INSERT INTO sys_user(username,password_hash,real_name,email,phone,role_id,status) "
            "VALUES(?,?,?,?,?,?,1)",
            (username, generate_password_hash(pwd), real_name, email, phone, role["role_id"]))
        write_log("用户信息管理", "用户注册", f"新用户 {username}（ID={uid}）注册成功")
        flash("注册成功，请登录", "ok")
        return redirect(url_for("auth.login"))

    return render_template("auth/register.html", form={})


@bp.route("/logout")
def logout():
    u = current_user()
    if u:
        write_log("用户信息管理", "退出登录", f"用户 {u['username']} 退出")
    session.clear()
    return redirect(url_for("auth.login"))


@bp.route("/")
@login_required
def dashboard():
    from core.report import trend_by_dim, trend_by_day
    from core.auth import user_perms
    return render_template(
        "common/dashboard.html",
        ov=overview(),
        city=trend_by_dim("city", 8),
        bigcat=trend_by_dim("big_category", 8),
        trend=trend_by_day(14),
        perms=sorted(user_perms()),
    )
