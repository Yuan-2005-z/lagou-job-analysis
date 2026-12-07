# -*- coding: utf-8 -*-
"""认证与授权：登录态、权限点校验、操作日志"""
from functools import wraps

from flask import session, redirect, url_for, request, flash, g, jsonify

import db


# ----------------------------------------------------------------------
# 当前用户与权限
# ----------------------------------------------------------------------
def current_user():
    if "user" in g:
        return g.user
    uid = session.get("user_id")
    if not uid:
        g.user = None
        return None
    row = db.query(
        "SELECT u.*, r.role_code, r.role_name FROM sys_user u "
        "JOIN sys_role r ON r.role_id = u.role_id WHERE u.user_id = ?", (uid,), one=True)
    # 已注销或被停用的账号立刻失效
    if row is None or row["status"] != 1:
        session.clear()
        g.user = None
    else:
        g.user = row
    return g.user


def user_perms(role_id=None):
    if "perms" in g:
        return g.perms
    u = current_user()
    if not u:
        g.perms = set()
        return g.perms
    rid = role_id or u["role_id"]
    rows = db.query(
        "SELECT p.perm_code FROM sys_role_permission rp "
        "JOIN sys_permission p ON p.perm_id = rp.perm_id WHERE rp.role_id = ?", (rid,))
    g.perms = {r["perm_code"] for r in rows}
    return g.perms


def has_perm(code):
    return code in user_perms()


# ----------------------------------------------------------------------
# 装饰器
# ----------------------------------------------------------------------
def login_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        if not current_user():
            if request.path.startswith("/api/"):
                return jsonify(code=401, msg="登录已失效，请重新登录"), 401
            return redirect(url_for("auth.login", next=request.path))
        return fn(*a, **kw)
    return wrapper


def perm_required(code):
    def deco(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            u = current_user()
            if not u:
                if request.path.startswith("/api/"):
                    return jsonify(code=401, msg="登录已失效，请重新登录"), 401
                return redirect(url_for("auth.login", next=request.path))
            if not has_perm(code):
                if request.path.startswith("/api/"):
                    return jsonify(code=403, msg="无该功能权限"), 403
                flash("当前角色没有该功能权限，请联系管理员分配。", "error")
                return redirect(url_for("auth.dashboard"))
            return fn(*a, **kw)
        return wrapper
    return deco


# ----------------------------------------------------------------------
# 操作日志
# ----------------------------------------------------------------------
def write_log(module, action, detail=""):
    try:
        u = current_user()
        db.execute(
            "INSERT INTO sys_log(user_id,username,module,action,detail,ip) VALUES(?,?,?,?,?,?)",
            (u["user_id"] if u else None,
             u["username"] if u else "system",
             module, action, str(detail)[:800],
             request.remote_addr or "-"))
    except Exception:
        # 日志失败不影响主流程（含无请求上下文的命令行导入场景）
        pass


def login_user(user_row):
    session.clear()
    session["user_id"] = user_row["user_id"]
    session["username"] = user_row["username"]
    session["role_code"] = user_row["role_code"]
    session.permanent = True
    db.execute("UPDATE sys_user SET last_login_at = datetime('now','localtime') WHERE user_id=?",
               (user_row["user_id"],))
    g.pop("user", None)
    g.pop("perms", None)
