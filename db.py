# -*- coding: utf-8 -*-
"""数据库访问层：连接管理 + 建表 + 种子数据初始化"""
import sqlite3
from flask import g
from werkzeug.security import generate_password_hash

from config import DB_PATH, SCHEMA_PATH


def get_db():
    """每个请求复用同一个连接；row_factory 让查询结果支持按列名取值"""
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH, timeout=30)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
        g.db.execute("PRAGMA journal_mode = WAL")
    return g.db


def close_db(e=None):
    db = g.pop("db", None)
    if db is not None:
        db.commit()
        db.close()


def query(sql, args=(), one=False):
    cur = get_db().execute(sql, args)
    rows = cur.fetchall()
    cur.close()
    return (rows[0] if rows else None) if one else rows


def execute(sql, args=()):
    db = get_db()
    cur = db.execute(sql, args)
    db.commit()
    last_id = cur.lastrowid
    cur.close()
    return last_id


def executemany(sql, seq):
    db = get_db()
    cur = db.executemany(sql, seq)
    db.commit()
    n = cur.rowcount
    cur.close()
    return n


def paged(sql_count, sql_rows, args, page, per_page):
    """通用分页：返回 (rows, total, pages)"""
    total = query(sql_count, args, one=True)[0]
    pages = max(1, (total + per_page - 1) // per_page)
    page = min(max(1, page), pages)
    rows = query(sql_rows + " LIMIT ? OFFSET ?", tuple(args) + (per_page, (page - 1) * per_page))
    return rows, total, pages


# ----------------------------------------------------------------------
# 初始化
# ----------------------------------------------------------------------
PERMS = [
    # (code, name, module, sort)
    ("user:register", "用户注册", "用户信息管理", 1),
    ("user:edit", "信息修改", "用户信息管理", 2),
    ("user:cancel", "账号注销", "用户信息管理", 3),
    ("data:import", "岗位数据导入", "招聘数据管理", 1),
    ("data:query", "岗位信息查询", "招聘数据管理", 2),
    ("data:clean", "数据清洗校验", "招聘数据管理", 3),
    ("data:fix", "异常数据修正", "招聘数据管理", 4),
    ("analysis:rule", "分析规则设置", "岗位需求分析", 1),
    ("analysis:filter", "岗位特征筛选", "岗位需求分析", 2),
    ("analysis:audit", "分析结果审核", "岗位需求分析", 3),
    ("analysis:record", "分析结果记录", "岗位需求分析", 4),
    ("analysis:feedback", "分析结果反馈", "岗位需求分析", 5),
    ("predict:model", "预测模型设置", "薪资预测", 1),
    ("predict:run", "薪资水平预测", "薪资预测", 2),
    ("predict:audit", "预测结果审核", "薪资预测", 3),
    ("predict:feedback", "预测结果反馈", "薪资预测", 4),
    ("perm:user", "用户权限管理", "系统权限管理", 1),
    ("perm:role", "角色权限分配", "系统权限管理", 2),
    ("report:trend", "招聘趋势统计分析", "统计报表与日志管理", 1),
    ("report:export", "统计报表导出", "统计报表与日志管理", 2),
    ("log:view", "系统操作日志", "统计报表与日志管理", 3),
]

ROLES = [
    ("admin", "管理员", "拥有全部功能权限"),
    ("user", "普通用户", "只读：查询岗位、查看分析结果与统计报表"),
]

# 角色 -> 权限码（admin 单独处理为全部 21 项）
# 普通用户：负责业务全流程（导入 -> 清洗 -> 分析 -> 预测 -> 导出），不含审核与系统管理
ROLE_PERMS = {
    "user": [
        "user:edit", "user:cancel",
        "data:import", "data:query", "data:clean", "data:fix",
        "analysis:rule", "analysis:filter", "analysis:record", "analysis:feedback",
        "predict:model", "predict:run", "predict:feedback",
        "report:trend", "report:export",
    ],
}

DEFAULT_USERS = [
    ("admin", "Admin@123", "系统管理员", "admin@lagou.local", "13800000001", "admin"),
    ("user", "User@123", "普通用户", "user@lagou.local", "13800000002", "user"),
]

CLEAN_RULES = [
    ("CL001", "HTML 标签清洗", "格式清洗", "detail_clean",
     "strip_html", "去除 positionDetail 中的 HTML 标签、&nbsp; 与多余换行，保留正文。"),
    ("CL002", "薪资文本解析", "格式清洗", "salary_text",
     "parse_salary", "将 '25k-40k' 形式解析为 salary_min / salary_max / salary_avg 数值字段。"),
    ("CL003", "岗位记录去重", "去重", "position_id",
     "dedup", "以 position_id 为业务主键去重，重复记录只保留首次出现的一条。"),
    ("CL004", "异常薪资标记", "异常值", "salary_avg",
     "iqr_3sigma", "同时满足 IQR 与 3σ 判定的薪资视为异常，标记 data_status=待修正。"),
    ("CL005", "缺失值处理", "缺失值", "industry",
     "fill_unknown", "行业、区县等非关键字段缺失时填充为 '未知'，不丢弃整条记录。"),
]


def init_db(force=False):
    """建表 + 写入种子数据；force=True 时先清空业务表（保留表结构）"""
    import os
    if force and os.path.exists(DB_PATH):
        os.remove(DB_PATH)
        for suffix in ("-wal", "-shm"):
            p = DB_PATH + suffix
            if os.path.exists(p):
                os.remove(p)

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
        conn.executescript(f.read())

    # 权限
    for code, name, module, sort in PERMS:
        conn.execute(
            "INSERT OR IGNORE INTO sys_permission(perm_code,perm_name,module,sort_no) VALUES(?,?,?,?)",
            (code, name, module, sort))

    # 角色
    for code, name, remark in ROLES:
        conn.execute("INSERT OR IGNORE INTO sys_role(role_code,role_name,remark) VALUES(?,?,?)",
                     (code, name, remark))

    perm_id = {r["perm_code"]: r["perm_id"] for r in conn.execute("SELECT * FROM sys_permission")}
    role_id = {r["role_code"]: r["role_id"] for r in conn.execute("SELECT * FROM sys_role")}

    # 角色权限（admin 全量）
    for rcode, rid in role_id.items():
        codes = list(perm_id.keys()) if rcode == "admin" else ROLE_PERMS.get(rcode, [])
        for c in codes:
            conn.execute("INSERT OR IGNORE INTO sys_role_permission(role_id,perm_id) VALUES(?,?)",
                         (rid, perm_id[c]))

    # 默认用户
    for uname, pwd, real, mail, phone, rcode in DEFAULT_USERS:
        exists = conn.execute("SELECT 1 FROM sys_user WHERE username=?", (uname,)).fetchone()
        if not exists:
            conn.execute(
                "INSERT INTO sys_user(username,password_hash,real_name,email,phone,role_id,status)"
                " VALUES(?,?,?,?,?,?,1)",
                (uname, generate_password_hash(pwd), real, mail, phone, role_id[rcode]))

    # 清洗规则
    for code, name, rtype, field, param, desc in CLEAN_RULES:
        conn.execute(
            "INSERT OR IGNORE INTO clean_rule(rule_code,rule_name,rule_type,target_field,param,"
            "enabled,description,updated_at) VALUES(?,?,?,?,?,1,?,datetime('now','localtime'))",
            (code, name, rtype, field, param, desc))

    conn.commit()
    conn.close()


def init_app(app):
    app.teardown_appcontext(close_db)
