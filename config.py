# -*- coding: utf-8 -*-
"""全局配置：路径、分页、上传限制、模型参数默认值"""
import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
EXPORT_DIR = os.path.join(BASE_DIR, "exports")
MODEL_DIR = os.path.join(BASE_DIR, "models")

DB_PATH = os.path.join(DATA_DIR, "lagou.db")
SCHEMA_PATH = os.path.join(BASE_DIR, "schema.sql")

for _d in (DATA_DIR, UPLOAD_DIR, EXPORT_DIR, MODEL_DIR):
    os.makedirs(_d, exist_ok=True)

# 薪资解析正则：适配 "25k-40k"、"15-30K"、"20k-35k·15薪"
SALARY_RE = r"(\d+(?:\.\d+)?)\s*[kK千]"


class Config:
    SECRET_KEY = "lagou-analysis-system-2026-secret"
    JSON_AS_ASCII = False
    MAX_CONTENT_LENGTH = 64 * 1024 * 1024     # 单文件上传上限 64MB
    SESSION_COOKIE_HTTPONLY = True
    PER_PAGE = 20                              # 列表默认每页条数
    PER_PAGE_CHOICES = (10, 20, 50, 100)

    # 薪资解析正则：适配 "25k-40k"、"15-30K"、"20k-35k·15薪"
    SALARY_RE = r"(\d+(?:\.\d+)?)\s*[kK千]"

    # 薪资预测可选算法及默认超参数
    ALGOS = {
        "RandomForest": {
            "label": "随机森林回归",
            "default": {"n_estimators": 300, "max_depth": 24, "min_samples_leaf": 1, "n_jobs": -1},
        },
        "GradientBoosting": {
            "label": "梯度提升回归",
            "default": {"n_estimators": 150, "learning_rate": 0.1, "max_depth": 5},
        },
        "Ridge": {
            "label": "岭回归",
            "default": {"alpha": 1.0},
        },
    }

    # 参与建模的类别型特征
    FEATURES = {
        "city": "城市",
        "edu_level": "学历",
        "work_year": "工作经验",
        "big_category": "岗位大类",
        "category": "岗位子类",
        "company_size": "公司规模",
        "industry": "行业领域",
        "finance_stage": "融资阶段",
    }


# 模块级别名，供 core / blueprints 直接 import
ALGOS = Config.ALGOS
FEATURES = Config.FEATURES
