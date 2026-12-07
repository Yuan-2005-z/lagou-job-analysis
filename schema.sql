-- =====================================================================
-- 基于互联网招聘数据的岗位需求分析与薪资预测系统  数据库结构 (SQLite 3)
-- 共 15 张表，覆盖功能层次图六个一级模块
-- =====================================================================

PRAGMA foreign_keys = ON;

-- ---------- 1. 系统权限管理：角色 ----------
CREATE TABLE IF NOT EXISTS sys_role (
    role_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    role_code   TEXT NOT NULL UNIQUE,
    role_name   TEXT NOT NULL,
    remark      TEXT,
    created_at  TEXT DEFAULT (datetime('now','localtime'))
);

-- ---------- 2. 系统权限管理：权限点 ----------
CREATE TABLE IF NOT EXISTS sys_permission (
    perm_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    perm_code   TEXT NOT NULL UNIQUE,       -- 形如 data:import
    perm_name   TEXT NOT NULL,
    module      TEXT NOT NULL,              -- 对应功能层次图一级模块
    sort_no     INTEGER DEFAULT 0
);

-- ---------- 3. 系统权限管理：角色-权限关联 ----------
CREATE TABLE IF NOT EXISTS sys_role_permission (
    role_id     INTEGER NOT NULL,
    perm_id     INTEGER NOT NULL,
    PRIMARY KEY (role_id, perm_id),
    FOREIGN KEY (role_id) REFERENCES sys_role(role_id) ON DELETE CASCADE,
    FOREIGN KEY (perm_id) REFERENCES sys_permission(perm_id) ON DELETE CASCADE
);

-- ---------- 4. 用户信息管理：用户 ----------
CREATE TABLE IF NOT EXISTS sys_user (
    user_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    real_name     TEXT,
    email         TEXT,
    phone         TEXT,
    role_id       INTEGER NOT NULL,
    status        INTEGER NOT NULL DEFAULT 1,   -- 1 正常 / 0 停用 / 2 已注销
    last_login_at TEXT,
    created_at    TEXT DEFAULT (datetime('now','localtime')),
    updated_at    TEXT,
    FOREIGN KEY (role_id) REFERENCES sys_role(role_id)
);
CREATE INDEX IF NOT EXISTS idx_user_role ON sys_user(role_id);

-- ---------- 5. 招聘数据管理：导入批次 ----------
CREATE TABLE IF NOT EXISTS import_batch (
    batch_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_no     TEXT NOT NULL UNIQUE,          -- IMP20261110xxxxxx
    file_name    TEXT NOT NULL,
    total_rows   INTEGER DEFAULT 0,
    success_rows INTEGER DEFAULT 0,
    fail_rows    INTEGER DEFAULT 0,
    status       TEXT DEFAULT '导入中',          -- 导入中 / 已完成 / 失败
    operator_id  INTEGER,
    created_at   TEXT DEFAULT (datetime('now','localtime'))
);

-- ---------- 6. 招聘数据管理：原始岗位数据 ----------
CREATE TABLE IF NOT EXISTS job_raw (
    raw_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id      INTEGER,
    position_id   TEXT,
    position_name TEXT,
    category      TEXT,
    big_category  TEXT,
    company_id    TEXT,
    company_name  TEXT,
    company_size  TEXT,
    industry      TEXT,
    finance_stage TEXT,
    position_type TEXT,
    city          TEXT,
    district      TEXT,
    salary_text   TEXT,
    work_year     TEXT,
    job_nature    TEXT,
    education     TEXT,
    detail        TEXT,
    advantage     TEXT,
    publish_time  TEXT,
    FOREIGN KEY (batch_id) REFERENCES import_batch(batch_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_raw_batch ON job_raw(batch_id);
CREATE INDEX IF NOT EXISTS idx_raw_pid   ON job_raw(position_id);

-- ---------- 7. 招聘数据管理：标准岗位数据（清洗后） ----------
CREATE TABLE IF NOT EXISTS job_info (
    job_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    raw_id        INTEGER,
    position_id   TEXT UNIQUE,
    position_name TEXT,
    category      TEXT,
    big_category  TEXT,
    company_id    TEXT,
    company_name  TEXT,
    company_size  TEXT,
    industry      TEXT,
    finance_stage TEXT,
    city          TEXT,
    district      TEXT,
    salary_text   TEXT,
    salary_min    REAL,
    salary_max    REAL,
    salary_avg    REAL,
    work_year     TEXT,
    edu_level     TEXT,
    job_nature    TEXT,
    detail_clean  TEXT,
    data_status   TEXT DEFAULT '正常',           -- 正常 / 待修正 / 已修正 / 异常
    quality_flag  TEXT,                          -- 质量问题标记，逗号分隔
    publish_time  TEXT,
    created_at    TEXT DEFAULT (datetime('now','localtime')),
    FOREIGN KEY (raw_id) REFERENCES job_raw(raw_id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_job_city   ON job_info(city);
CREATE INDEX IF NOT EXISTS idx_job_bigcat ON job_info(big_category);
CREATE INDEX IF NOT EXISTS idx_job_edu    ON job_info(edu_level);
CREATE INDEX IF NOT EXISTS idx_job_sal    ON job_info(salary_avg);
CREATE INDEX IF NOT EXISTS idx_job_status ON job_info(data_status);

-- ---------- 8. 招聘数据管理：数据清洗规则 ----------
CREATE TABLE IF NOT EXISTS clean_rule (
    rule_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    rule_code   TEXT NOT NULL UNIQUE,
    rule_name   TEXT NOT NULL,
    rule_type   TEXT NOT NULL,                  -- 格式清洗 / 缺失值 / 去重 / 异常值
    target_field TEXT,
    param       TEXT,
    enabled     INTEGER NOT NULL DEFAULT 1,
    description TEXT,
    updated_at  TEXT
);

-- ---------- 9. 岗位需求分析：分析规则 ----------
CREATE TABLE IF NOT EXISTS analysis_rule (
    rule_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    rule_name    TEXT NOT NULL,
    dim_field    TEXT NOT NULL,                 -- city / big_category / edu_level / work_year ...
    metric       TEXT NOT NULL DEFAULT 'count',  -- count / avg_salary / median_salary
    filters      TEXT,                          -- JSON 字符串
    top_n        INTEGER DEFAULT 10,
    creator_id   INTEGER,
    created_at   TEXT DEFAULT (datetime('now','localtime')),
    FOREIGN KEY (creator_id) REFERENCES sys_user(user_id)
);

-- ---------- 10. 岗位需求分析：分析结果（含审核与留档） ----------
CREATE TABLE IF NOT EXISTS analysis_result (
    result_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    rule_id      INTEGER,
    title        TEXT NOT NULL,
    dim_field    TEXT,
    metric       TEXT,
    filters      TEXT,
    payload      TEXT,                          -- JSON 明细
    summary      TEXT,                          -- 文字结论
    audit_status TEXT NOT NULL DEFAULT '待审核', -- 待审核 / 已通过 / 已驳回
    auditor_id   INTEGER,
    audit_time   TEXT,
    audit_remark TEXT,
    creator_id   INTEGER,
    created_at   TEXT DEFAULT (datetime('now','localtime')),
    FOREIGN KEY (rule_id) REFERENCES analysis_rule(rule_id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_ar_status ON analysis_result(audit_status);

-- ---------- 11. 分析/预测结果反馈 ----------
CREATE TABLE IF NOT EXISTS biz_feedback (
    fb_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    target_type TEXT NOT NULL,                  -- analysis / predict
    target_id   INTEGER NOT NULL,
    content     TEXT NOT NULL,
    rating      INTEGER DEFAULT 5,
    user_id     INTEGER,
    created_at  TEXT DEFAULT (datetime('now','localtime')),
    FOREIGN KEY (user_id) REFERENCES sys_user(user_id)
);
CREATE INDEX IF NOT EXISTS idx_fb_target ON biz_feedback(target_type, target_id);

-- ---------- 12. 薪资预测：模型配置 ----------
CREATE TABLE IF NOT EXISTS salary_model (
    model_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    model_name   TEXT NOT NULL,
    algo         TEXT NOT NULL,                 -- RandomForest / GradientBoosting / Ridge
    params       TEXT,                          -- JSON 超参数
    feature_conf TEXT,                          -- JSON 启用特征
    train_ratio  REAL DEFAULT 0.8,
    sample_count INTEGER,
    r2           REAL,
    mae          REAL,
    rmse         REAL,
    model_path   TEXT,
    status       TEXT DEFAULT '已训练',
    creator_id   INTEGER,
    created_at   TEXT DEFAULT (datetime('now','localtime'))
);

-- ---------- 13. 薪资预测：预测记录（含审核） ----------
CREATE TABLE IF NOT EXISTS salary_prediction (
    pred_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    model_id     INTEGER,
    input_json   TEXT,
    pred_salary  REAL,
    pred_range   TEXT,
    audit_status TEXT NOT NULL DEFAULT '待审核',
    auditor_id   INTEGER,
    audit_time   TEXT,
    audit_remark TEXT,
    creator_id   INTEGER,
    created_at   TEXT DEFAULT (datetime('now','localtime')),
    FOREIGN KEY (model_id) REFERENCES salary_model(model_id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_pred_status ON salary_prediction(audit_status);

-- ---------- 14. 统计报表与日志：操作日志 ----------
CREATE TABLE IF NOT EXISTS sys_log (
    log_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER,
    username   TEXT,
    module     TEXT,
    action     TEXT,
    detail     TEXT,
    ip         TEXT,
    created_at TEXT DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS idx_log_time ON sys_log(created_at);
CREATE INDEX IF NOT EXISTS idx_log_user ON sys_log(username);

-- ---------- 15. 统计报表与日志：报表导出记录 ----------
CREATE TABLE IF NOT EXISTS report_export (
    export_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    report_type TEXT NOT NULL,
    file_name   TEXT NOT NULL,
    row_count   INTEGER,
    operator_id INTEGER,
    created_at  TEXT DEFAULT (datetime('now','localtime'))
);
