# -*- coding: utf-8 -*-
"""用户信息管理（个人信息、注销） + 系统权限管理（用户权限、角色权限）"""
from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from werkzeug.security import check_password_hash, generate_password_hash

import db
from core.auth import current_user, login_required, perm_required, write_log, has_perm

bp = Blueprint("user", __name__, url_prefix="/user")


# ----------------------------------------------------------------------
# 个人信息
# ----------------------------------------------------------------------
@bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    u = current_user()
    if request.method == "POST":
        f = request.form
        real_name = (f.get("real_name") or "").strip()
        email = (f.get("email") or "").strip()
        phone = (f.get("phone") or "").strip()
        old_pwd = f.get("old_password") or ""
        new_pwd = f.get("new_password") or ""

        if email and "@" not in email:
            flash("邮箱格式不正确", "error")
            return redirect(url_for("user.profile"))
        if phone and not (phone.isdigit() and len(phone) == 11):
            flash("手机号需为 11 位数字", "error")
            return redirect(url_for("user.profile"))

        if new_pwd:
            if not check_password_hash(u["password_hash"], old_pwd):
                flash("原密码错误，密码未修改", "error")
                return redirect(url_for("user.profile"))
            if len(new_pwd) < 6:
                flash("新密码至少 6 位", "error")
                return redirect(url_for("user.profile"))
            db.execute("UPDATE sys_user SET password_hash=? WHERE user_id=?",
                       (generate_password_hash(new_pwd), u["user_id"]))
            write_log("用户信息管理", "信息修改", "修改登录密码")

        db.execute(
            "UPDATE sys_user SET real_name=?,email=?,phone=?,updated_at=datetime('now','localtime') "
            "WHERE user_id=?", (real_name, email, phone, u["user_id"]))
        write_log("用户信息管理", "信息修改",
                  f"更新个人资料：姓名={real_name}，邮箱={email}，手机={phone}")
        flash("个人信息已保存", "ok")
        return redirect(url_for("user.profile"))

    logs = db.query("SELECT * FROM sys_log WHERE user_id=? ORDER BY log_id DESC LIMIT 8",
                    (u["user_id"],))
    return render_template("user/profile.html", u=u, logs=logs)


@bp.route("/cancel", methods=["POST"])
@login_required
def cancel_account():
    """账号注销：置为已注销（status=2），保留历史数据以便审计追溯"""
    u = current_user()
    pwd = request.form.get("password") or ""
    if not check_password_hash(u["password_hash"], pwd):
        flash("密码不正确，注销未执行", "error")
        return redirect(url_for("user.profile"))
    db.execute("UPDATE sys_user SET status=2,updated_at=datetime('now','localtime') "
               "WHERE user_id=?", (u["user_id"],))
    write_log("用户信息管理", "账号注销", f"用户 {u['username']} 主动注销账号")
    session.clear()
    flash("账号已注销，感谢使用", "ok")
    return redirect(url_for("auth.login"))


# ----------------------------------------------------------------------
# 系统权限管理：用户权限管理
# ----------------------------------------------------------------------
@bp.route("/list")
@perm_required("perm:user")
def user_list():
    kw = (request.args.get("kw") or "").strip()
    page = int(request.args.get("page", 1))
    where, args = ["1=1"], []
    if kw:
        where.append("(u.username LIKE ? OR u.real_name LIKE ?)")
        args.extend([f"%{kw}%", f"%{kw}%"])
    w = " AND ".join(where)
    rows, total, pages = db.paged(
        f"SELECT COUNT(*) FROM sys_user u WHERE {w}",
        f"SELECT u.*, r.role_name, r.role_code FROM sys_user u "
        f"JOIN sys_role r ON r.role_id=u.role_id WHERE {w} ORDER BY u.user_id",
        args, page, 20)
    roles = db.query("SELECT * FROM sys_role ORDER BY role_id")
    return render_template("user/list.html", rows=rows, total=total, pages=pages,
                           page=page, kw=kw, roles=roles)


@bp.route("/toggle", methods=["POST"])
@perm_required("perm:user")
def toggle_status():
    uid = int(request.form["user_id"])
    u = db.query("SELECT * FROM sys_user WHERE user_id=?", (uid,), one=True)
    if not u:
        flash("用户不存在", "error")
        return redirect(url_for("user.user_list"))
    if u["username"] == "admin":
        flash("内置管理员账号不可停用", "error")
        return redirect(url_for("user.user_list"))

    new = 0 if u["status"] == 1 else 1
    db.execute("UPDATE sys_user SET status=? WHERE user_id=?", (new, uid))
    write_log("系统权限管理", "用户权限管理",
              f"{'停用' if new == 0 else '启用'}用户 {u['username']}")
    flash(f"已{'停用' if new == 0 else '启用'}用户 {u['username']}", "ok")
    return redirect(url_for("user.user_list"))


@bp.route("/assign-role", methods=["POST"])
@perm_required("perm:user")
def assign_role():
    uid = int(request.form["user_id"])
    rid = int(request.form["role_id"])
    u = db.query("SELECT * FROM sys_user WHERE user_id=?", (uid,), one=True)
    if u and u["username"] == "admin":
        flash("内置管理员账号角色不可变更", "error")
        return redirect(url_for("user.user_list"))
    db.execute("UPDATE sys_user SET role_id=? WHERE user_id=?", (rid, uid))
    r = db.query("SELECT role_name FROM sys_role WHERE role_id=?", (rid,), one=True)
    write_log("系统权限管理", "用户权限管理", f"用户 {u['username']} 角色改为 {r['role_name']}")
    flash("角色已更新", "ok")
    return redirect(url_for("user.user_list"))


# ----------------------------------------------------------------------
# 系统权限管理：角色权限分配
# ----------------------------------------------------------------------
@bp.route("/roles")
@perm_required("perm:role")
def role_list():
    roles = db.query("SELECT * FROM sys_role ORDER BY role_id")
    perms = db.query("SELECT * FROM sys_permission ORDER BY module, sort_no")
    # 已分配的权限按角色分组
    assigned = {}
    for r in db.query("SELECT rp.role_id, p.perm_code FROM sys_role_permission rp "
                      "JOIN sys_permission p ON p.perm_id=rp.perm_id"):
        assigned.setdefault(r["role_id"], set()).add(r["perm_code"])

    modules = {}
    for p in perms:
        modules.setdefault(p["module"], []).append(p)

    return render_template("user/roles.html", roles=roles, modules=modules,
                           assigned=assigned)


@bp.route("/roles/save", methods=["POST"])
@perm_required("perm:role")
def save_role_perms():
    rid = int(request.form["role_id"])
    codes = request.form.getlist("perm")
    role = db.query("SELECT * FROM sys_role WHERE role_id=?", (rid,), one=True)
    if role["role_code"] == "admin":
        flash("超级管理员角色权限固定为全部，不允许修改", "error")
        return redirect(url_for("user.role_list"))

    db.execute("DELETE FROM sys_role_permission WHERE role_id=?", (rid,))
    if codes:
        placeholders = ",".join("?" * len(codes))
        ids = db.query(f"SELECT perm_id FROM sys_permission WHERE perm_code IN ({placeholders})",
                       codes)
        db.executemany("INSERT INTO sys_role_permission(role_id,perm_id) VALUES(?,?)",
                       [(rid, r["perm_id"]) for r in ids])
    write_log("系统权限管理", "角色权限分配",
              f"角色 {role['role_name']} 权限更新为 {len(codes)} 项")
    flash(f"角色「{role['role_name']}」权限已保存", "ok")
    return redirect(url_for("user.role_list"))
