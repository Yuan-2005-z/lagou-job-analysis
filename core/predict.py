# -*- coding: utf-8 -*-
"""薪资预测：模型配置、训练评估、在线预测、审核与反馈"""
import json
import os
import time

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

import db
from config import ALGOS, FEATURES, MODEL_DIR
from core.auth import write_log

CAT_FEATURES = ["city", "edu_level", "work_year", "big_category", "category",
                "company_size", "industry", "finance_stage"]


def _build_estimator(algo, params):
    if algo == "RandomForest":
        return RandomForestRegressor(random_state=42, **params)
    if algo == "GradientBoosting":
        return GradientBoostingRegressor(random_state=42, **params)
    if algo == "Ridge":
        return Ridge(**params)
    raise ValueError(f"不支持的算法：{algo}")


def load_samples(feature_conf=None):
    """从标准岗位表取训练样本；feature_conf 可裁剪特征列"""
    feats = [f for f in (feature_conf or CAT_FEATURES) if f in CAT_FEATURES]
    if not feats:
        feats = CAT_FEATURES
    cols = ",".join(feats)
    rows = db.query(
        f"SELECT {cols}, salary_avg FROM job_info "
        f"WHERE salary_avg IS NOT NULL AND salary_avg BETWEEN 3 AND 200 AND data_status != '异常'")
    df = pd.DataFrame([dict(r) for r in rows])
    for f in feats:
        df[f] = df[f].fillna("未知").astype(str)
    return df, feats


def train_model(model_name, algo, params=None, train_ratio=0.8,
                feature_conf=None, creator_id=None):
    """训练并落盘，返回模型评估字典"""
    t0 = time.time()
    df, feats = load_samples(feature_conf)
    if len(df) < 100:
        raise ValueError("可用样本不足 100 条，请先导入并清洗数据")

    X, y = df[feats], df["salary_avg"].astype(float)
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, train_size=train_ratio, random_state=42)

    p = dict(ALGOS[algo]["default"])
    p.update(params or {})

    # 类别特征做 One-Hot，低频类别（<30 次）合并为"其他"，避免维度爆炸
    pre = ColumnTransformer(
        [("cat", OneHotEncoder(handle_unknown="ignore", min_frequency=30,
                               sparse_output=True), feats)],
        remainder="drop")
    est = _build_estimator(algo, p)
    pipe = Pipeline([("pre", pre), ("est", est)])

    if algo == "Ridge":
        # 线性模型对量纲敏感，先标准化
        pipe = Pipeline([("pre", pre), ("sc", StandardScaler(with_mean=False)), ("est", est)])

    pipe.fit(X_tr, y_tr)

    pred = pipe.predict(X_te)
    r2 = float(r2_score(y_te, pred))
    mae = float(mean_absolute_error(y_te, pred))
    rmse = float(np.sqrt(mean_squared_error(y_te, pred)))

    fname = f"salary_{algo.lower()}_{int(time.time())}.joblib"
    path = os.path.join(MODEL_DIR, fname)
    # compress=3：未压缩时随机森林模型约 116MB，压缩后 22MB，加载耗时增加约 0.5s
    joblib.dump({"pipe": pipe, "features": feats, "mae": mae, "rmse": rmse}, path, compress=3)

    mid = db.execute(
        "INSERT INTO salary_model(model_name,algo,params,feature_conf,train_ratio,"
        "sample_count,r2,mae,rmse,model_path,status,creator_id) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,'已训练',?)",
        (model_name, algo, json.dumps(p, ensure_ascii=False),
         json.dumps(feats, ensure_ascii=False), train_ratio, int(len(df)),
         round(r2, 4), round(mae, 4), round(rmse, 4), fname, creator_id))

    write_log("薪资预测", "预测模型设置",
              f"训练模型《{model_name}》{algo}，样本 {len(df)}，R²={r2:.4f}，MAE={mae:.2f}k")
    return {"model_id": mid, "r2": round(r2, 4), "mae": round(mae, 4),
            "rmse": round(rmse, 4), "samples": int(len(df)),
            "elapsed": round(time.time() - t0, 2), "path": fname}


def get_model(model_id=None):
    if model_id:
        return db.query("SELECT * FROM salary_model WHERE model_id=?", (model_id,), one=True)
    return db.query("SELECT * FROM salary_model ORDER BY model_id DESC LIMIT 1", one=True)


def predict(model_row, payload):
    """单条预测：payload 为城市/学历/经验等表单字段"""
    path = os.path.join(MODEL_DIR, model_row["model_path"])
    if not os.path.exists(path):
        raise FileNotFoundError("模型文件已丢失，请重新训练")
    bundle = joblib.load(path)
    pipe, feats = bundle["pipe"], bundle["features"]

    row = {f: str(payload.get(f) or "未知") for f in feats}
    df = pd.DataFrame([row])
    val = float(pipe.predict(df)[0])
    val = max(1.0, round(val, 2))

    # 用测试集 MAE 作为区间半宽，比固定百分比更有统计依据
    mae = bundle.get("mae", 3.0)
    lo, hi = max(1.0, round(val - mae, 1)), round(val + mae, 1)
    return val, f"{lo}k-{hi}k（±MAE）"


def save_prediction(model_id, payload, val, rng, creator_id):
    pid = db.execute(
        "INSERT INTO salary_prediction(model_id,input_json,pred_salary,pred_range,"
        "audit_status,creator_id) VALUES(?,?,?,?,'待审核',?)",
        (model_id, json.dumps(payload, ensure_ascii=False), val, rng, creator_id))
    write_log("薪资预测", "薪资水平预测",
              f"模型 #{model_id} 预测薪资 {val}k，输入 {payload.get('city')}/{payload.get('edu_level')}/"
              f"{payload.get('work_year')}")
    return pid


def audit_prediction(pred_id, status, remark, auditor_id):
    if status not in ("已通过", "已驳回"):
        raise ValueError("审核状态只能是已通过或已驳回")
    db.execute(
        "UPDATE salary_prediction SET audit_status=?,auditor_id=?,"
        "audit_time=datetime('now','localtime'),audit_remark=? WHERE pred_id=?",
        (status, auditor_id, remark, pred_id))
    write_log("薪资预测", "预测结果审核", f"预测记录 #{pred_id} 审核结论：{status}，意见：{remark}")


def feature_importance(model_row, top_n=12):
    """树模型可取特征重要度，用于答辩时说明哪些因素最影响薪资"""
    path = os.path.join(MODEL_DIR, model_row["model_path"])
    if not os.path.exists(path):
        return []
    bundle = joblib.load(path)
    pipe = bundle["pipe"]
    est = pipe.named_steps["est"]
    if not hasattr(est, "feature_importances_"):
        return []
    names = pipe.named_steps["pre"].get_feature_names_out()
    imp = est.feature_importances_
    idx = np.argsort(imp)[::-1][:top_n]
    return [{"name": str(names[i]).replace("cat__", ""), "value": round(float(imp[i]), 4)}
            for i in idx]
