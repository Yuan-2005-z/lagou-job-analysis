# 基于互联网招聘数据的岗位需求分析与薪资预测系统

<p align="center">
  <img src="docs/screenshots/01-login.png" alt="登录页" width="100%">
</p>

<p align="center">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white">
  <img alt="Flask" src="https://img.shields.io/badge/Flask-3.x-000000?logo=flask&logoColor=white">
  <img alt="scikit-learn" src="https://img.shields.io/badge/scikit--learn-1.x-F7931E?logo=scikit-learn&logoColor=white">
  <img alt="SQLite" src="https://img.shields.io/badge/SQLite-3-003B57?logo=sqlite&logoColor=white">
  <img alt="License" src="https://img.shields.io/badge/use-course--project-6f42c1">
</p>

软件工程课程设计 · 完整可运行实现

- 后端：Python 3.10+ / Flask 3
- 数据库：SQLite 3（15 张表，含 RBAC 权限模型）
- 数据处理：pandas
- 机器学习：scikit-learn（随机森林 / 梯度提升 / 岭回归）
- 前端：Jinja2 模板 + 原生 CSS/JS，无构建步骤

---

## 界面预览

| 系统概览 | 岗位信息查询 |
| :---: | :---: |
| ![系统概览](docs/screenshots/02-dashboard.png) | ![岗位信息查询](docs/screenshots/03-data-list.png) |
| **数据清洗校验** | **分析结果详情** |
| ![数据清洗校验](docs/screenshots/04-data-clean.png) | ![分析结果详情](docs/screenshots/05-analysis-result.png) |
| **预测模型设置** | **薪资水平预测** |
| ![预测模型设置](docs/screenshots/06-predict-models.png) | ![薪资水平预测](docs/screenshots/07-predict-run.png) |
| **招聘趋势统计分析** | **角色权限分配** |
| ![招聘趋势统计分析](docs/screenshots/08-report-trend.png) | ![角色权限分配](docs/screenshots/09-user-roles.png) |
| **系统操作日志** | **岗位数据导入** |
| ![系统操作日志](docs/screenshots/10-logs.png) | ![岗位数据导入](docs/screenshots/11-data-import.png) |

> 以上截图取自内置数据集（原始 21,320 行，去重后 14,736 条标准岗位）的实际运行界面。

---

## 一、快速启动

### 方式一：双击 run.bat（Windows）

脚本会自动检查 Python、安装依赖、初始化数据库、导入内置数据集、打开浏览器。

### 方式二：命令行

```bash
cd lagou_system

# 1. 安装依赖
python -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

# 2. 建库 + 导入数据集（dataset/lagou.csv，21320 行）
python app.py seed dataset/lagou.csv

# 3. 启动服务
python app.py
```

浏览器打开 http://127.0.0.1:5000

### 内置账号

| 账号 | 密码 | 角色 | 可见范围 |
|------|------|------|----------|
| admin | Admin@123 | 管理员 | 全部 21 项权限（含审核、用户管理、角色分配、日志） |
| user | User@123 | 普通用户 | 15 项：导入、清洗、查询、分析、建模、预测、导出 |

> 两个账号对应两种典型使用场景：普通用户跑业务全流程，管理员负责审核与系统管理。答辩演示权限隔离时直接切换即可。

---

## 二、功能层次图 ↔ 代码对照

| 一级模块 | 二级功能 | 访问路径 | 实现位置 |
|---------|---------|---------|---------|
| **用户信息管理** | 用户注册 | `/register` | `blueprints/auth_routes.py:register` |
| | 账号登录 | `/login` | `blueprints/auth_routes.py:login` |
| | 信息修改 | `/user/profile` | `blueprints/user_routes.py:profile` |
| | 账号注销 | `/user/cancel` | `blueprints/user_routes.py:cancel_account` |
| **招聘数据管理** | 岗位数据导入 | `/data/import` | `blueprints/data_routes.py` + `core/etl.py:import_csv` |
| | 岗位信息查询 | `/data/list` | `blueprints/data_routes.py:job_list` |
| | 数据清洗校验 | `/data/clean` | `core/etl.py:clean_pipeline` |
| | 异常数据修正 | `/data/abnormal`、`/data/fix` | `core/etl.py:fix_job` |
| **岗位需求分析** | 分析规则设置 | `/analysis/rules` | `blueprints/analysis_routes.py:rules` |
| | 岗位特征筛选 | `/analysis/filter` | `core/analysis.py:filter_jobs` |
| | 分析结果审核 | `/analysis/audit` | `core/analysis.py:audit_result` |
| | 分析结果记录 | `/analysis/results`、`/analysis/save-result` | `core/analysis.py:save_result` |
| | 分析结果反馈 | `/analysis/feedback` | `core/analysis.py:add_feedback` |
| **薪资预测** | 预测模型设置 | `/predict/models`、`/predict/train` | `core/predict.py:train_model` |
| | 薪资水平预测 | `/predict/run` | `core/predict.py:predict` |
| | 预测结果审核 | `/predict/audit` | `core/predict.py:audit_prediction` |
| | 预测结果反馈 | `/predict/feedback` | `core/analysis.py:add_feedback` |
| **系统权限管理** | 用户权限管理 | `/user/list`、`/user/toggle`、`/user/assign-role` | `blueprints/user_routes.py` |
| | 角色权限分配 | `/user/roles`、`/user/roles/save` | `blueprints/user_routes.py:save_role_perms` |
| **统计报表与日志管理** | 招聘趋势统计分析 | `/report/trend` | `core/report.py:trend_by_dim` |
| | 统计报表导出 | `/report/export` | `core/report.py:export_jobs` |
| | 系统操作日志 | `/report/logs` | `core/auth.py:write_log` |

---

## 三、目录结构

```
lagou_system/
├── app.py                  应用入口：蓝图注册、错误页、CLI（init / seed）
├── config.py               全局配置：路径、分页、算法与超参数默认值、特征清单
├── db.py                   数据库层：连接池、分页封装、建表与种子数据
├── schema.sql              建表脚本（15 张表 + 索引）
├── core/
│   ├── auth.py             登录态、RBAC 权限装饰器、操作日志
│   ├── etl.py              CSV 导入、5 条清洗规则、质检、异常修正
│   ├── analysis.py         特征筛选、维度聚合、结果留档、审核、反馈
│   ├── predict.py          模型训练评估、模型持久化、在线预测、特征重要度
│   └── report.py           趋势聚合、CSV 导出、日志查询
├── blueprints/
│   ├── auth_routes.py      注册 / 登录 / 注销 / 首页看板
│   ├── user_routes.py      个人信息 + 用户与角色权限管理
│   ├── data_routes.py      导入 / 查询 / 清洗 / 修正
│   ├── analysis_routes.py  规则 / 筛选 / 结果 / 审核 / 反馈
│   ├── predict_routes.py   模型 / 预测 / 记录 / 审核 / 反馈
│   └── report_routes.py    趋势 / 导出 / 日志
├── templates/              19 个页面模板（按模块分目录）
├── static/css/app.css      全站样式（响应式，900px 以下侧栏收起）
├── dataset/lagou.csv       原始数据集（21,320 行 × 20 列）
├── data/lagou.db           运行时数据库（首次启动自动生成）
├── models/                 训练好的模型文件（joblib）
├── exports/                导出的 CSV 报表
└── uploads/                上传的数据文件留档
```

---

## 四、数据库设计（15 张表）

| 分组 | 表名 | 说明 |
|------|------|------|
| 用户与权限 | `sys_user` | 账号、密码哈希、状态（正常/停用/注销） |
| | `sys_role` | 角色：admin（管理员）/ user（普通用户） |
| | `sys_permission` | 21 个权限点，与二级功能一一对应 |
| | `sys_role_permission` | 角色-权限多对多 |
| 招聘数据 | `import_batch` | 导入批次与统计 |
| | `job_raw` | 原始数据整行留档，可重跑清洗 |
| | `job_info` | 标准岗位数据（薪资数值化、描述去标签、质检状态） |
| | `clean_rule` | 5 条清洗规则及启用开关 |
| 岗位需求分析 | `analysis_rule` | 维度、指标、筛选条件（JSON）、TopN |
| | `analysis_result` | 结果快照 + 审核状态与意见 |
| 薪资预测 | `salary_model` | 算法、超参数、特征配置、R²/MAE/RMSE、模型文件 |
| | `salary_prediction` | 输入条件、预测值与区间、审核状态 |
| 通用 | `biz_feedback` | 分析与预测共用的反馈表（target_type 区分） |
| | `sys_log` | 操作日志：模块、动作、详情、IP |
| | `report_export` | 报表导出流水 |

关键设计点：

1. **原始层与标准层分离**。`job_raw` 保留 CSV 原样，`job_info` 存清洗结果。改清洗规则后全量重跑不会丢失原始信息。
2. **业务主键去重**。`job_info.position_id` 唯一索引，导入用 `INSERT OR IGNORE`，重复数据自动跳过（本数据集 21,320 行中有 6,584 行重复）。
3. **审核状态内嵌主表**。`analysis_result` / `salary_prediction` 的 `audit_status` + `auditor_id` + `audit_time` + `audit_remark` 四字段，避免为审核单建表导致的多表连接。
4. **权限点与功能对齐**。`sys_permission` 的 21 条记录就是功能层次图的 21 个二级功能，答辩时可逐条指认。

---

## 五、关键算法说明

### 1. 数据清洗（`core/etl.py`）

| 规则 | 实现 | 效果 |
|------|------|------|
| CL001 HTML 标签清洗 | 正则替换 `<br />` 为换行，剥离标签，还原实体 | 21,233 条原始描述（99.6%）含 HTML，全部清理 |
| CL002 薪资文本解析 | 正则 `(\d+(?:\.\d+)?)\s*[kK千]` 取两个数 | 21,320 条全部解析成功，生成 min/max/avg |
| CL003 记录去重 | 按 `position_id` 去重 | 剔除 6,584 条重复，保留 14,736 条 |
| CL004 异常薪资标记 | IQR（1.5 倍）+ 3σ 双条件同时命中 | 标记 99 条薪资异常 |
| CL005 缺失值处理 | 非关键字段填「未知」，不丢整行 | 行业缺失 2,041 条保留 |

### 2. 需求分析（`core/analysis.py`）

按维度聚合，支持 9 个维度 × 3 个指标：

```sql
SELECT {维度} AS dim_val, COUNT(*) AS cnt, AVG(salary_avg) AS avg_sal,
       GROUP_CONCAT(salary_avg) AS raw_sal
FROM job_info WHERE {筛选条件} GROUP BY {维度} ORDER BY {排序} LIMIT N
```

中位数在 Python 侧对 `GROUP_CONCAT` 结果排序后计算，避免 SQLite 无 median 函数的问题。

### 3. 薪资预测（`core/predict.py`）

- **特征**：城市、学历、经验、岗位大类、岗位子类、公司规模、行业、融资阶段（8 个类别特征）
- **编码**：`OneHotEncoder(handle_unknown="ignore", min_frequency=30)`，低频类别合并为「其他」控制维度
- **目标变量**：薪资区间中点 `(salary_min + salary_max) / 2`
- **样本过滤**：3k ≤ salary_avg ≤ 200k，且 `data_status != '异常'`
- **实测效果**（14,668 条样本，8:2 划分）：

| 算法 | R² | MAE | 训练耗时 |
|------|-----|-----|---------|
| 随机森林（300 棵，深度 24） | **0.6115** | **5.07k** | 7.2 s |
| 梯度提升（150 轮，深度 5） | 0.55 左右 | 5.4k | 12 s |
| 岭回归 | 0.42 左右 | 6.8k | <1 s |

- **预测区间**：`预测值 ± 测试集 MAE`，比固定百分比更有统计依据

---

## 六、测试结果

### 页面冒烟测试（`test_smoke.py`）

19 个页面 + 详情页，全部返回 HTTP 200，失败 0。

### 业务流程测试（`test_flow.py`）

21 项用例全部通过（普通用户跑业务、管理员审核、越权拦截）：

```
[PASS] 普通用户进入岗位数据导入
[PASS] 普通用户训练预测模型 耗时 2.6s
[PASS] 普通用户薪资预测 预测值 29.13k
[PASS] 普通用户设置分析规则并执行
[PASS] 普通用户记录分析结果
[PASS] 普通用户不能审核分析结果（302）
[PASS] 管理员审核分析结果
[PASS] 普通用户提交反馈
[PASS] 普通用户导出统计报表
[PASS] 普通用户导出岗位明细 495076 bytes
[PASS] 普通用户修正异常数据
[PASS] 普通用户执行数据清洗
[PASS] 普通用户被拦截：角色权限分配（302）
[PASS] 普通用户被拦截：用户管理（302）
[PASS] 普通用户被拦截：操作日志（302）
[PASS] 管理员可访问角色权限分配
[PASS] 未登录访问被拦截（302）
[PASS] 用户注册
[PASS] 新用户登录
[PASS] 账号注销
[PASS] 注销后禁止登录
```

复现方式（服务启动后另开终端）：

```bash
python test_smoke.py
python test_flow.py
```

---

## 七、答辩准备

### 可能被问的问题

**Q1：为什么选 Flask 不选 Spring Boot？**
数据处理和建模都在 Python 生态（pandas、scikit-learn），Web 层用 Flask 可以让「导入—清洗—训练—预测」跑在同一进程，不需要跨语言调服务。课程设计周期短，Flask 的代码量约为同等 Spring Boot 项目的三分之一。

**Q2：权限是怎么实现的？**
标准 RBAC 三表模型。`sys_permission` 有 21 个权限点，与功能层次图的二级功能一一对应；`sys_role_permission` 存角色与权限的多对多关系；`sys_user.role_id` 指向角色。
后端用 `@perm_required("data:import")` 装饰器在每个路由上校验，前端侧边栏用 `has_perm()` 决定菜单是否渲染。两层都拦，改 URL 也进不去。

**Q3：数据量多大，处理要多久？**
原始 CSV 21,320 行 / 24 MB，其中 6,584 行 positionId 重复，去重后入库 14,736 条。全量导入 + 清洗约 15 秒；模型训练 7.2 秒。瓶颈在 `executemany` 批量写入，比逐条 INSERT 快约 40 倍。

**Q4：薪资为什么取区间中点？**
原始数据只有「25k-40k」这种区间，没有真实成交薪资。取中点是最小偏差估计，也是同类研究的通行做法。这一点在报告里需要说明，属于数据本身的局限。

**Q5：异常值怎么判定的？**
IQR 和 3σ 两个条件**同时命中**才标记，避免单一方法误杀。IQR 对偏态分布稳健，3σ 对正态假设敏感，两者取交集可以只抓出真正离谱的记录（比如 405k 的岗位），最终标记 99 条。

**Q6：R² 只有 0.61，是不是模型不行？**
招聘薪资本身受候选人能力、面试表现、谈判结果影响，仅凭 8 个结构化字段能解释 61% 的方差，在同类实证研究中属于正常水平。MAE 5.07k 意味着预测误差约在一个薪资档位内，可用于给求职者做区间参考，不适合精确报价。

**Q7：数据只有一天，趋势分析怎么做？**
这份数据集是 2024-01-07 的单日快照。趋势模块按 `create_at` 的日期聚合，系统支持多批次导入，导入多天数据后自然形成时间序列。答辩演示时可以说明这是数据源的限制，功能设计上已经预留。

**Q8：为什么不用深度学习？**
表格型结构化数据上，梯度提升树类模型的表现通常优于神经网络，且训练快、可解释（能输出特征重要度）。样本量 1.4 万，也不足以支撑深层网络。

### 演示顺序建议（8 分钟）

1. 登录 admin，看首页看板（30 秒）
2. 「岗位信息查询」筛北京 + Java，展示条件筛选（1 分钟）
3. 「数据清洗校验」展示 5 条规则与质量分布（1 分钟）
4. 「异常数据修正」改一条薪资，状态变「已修正」（1 分钟）
5. 「分析规则设置」建一条规则 → 执行 → 存档（1.5 分钟）
6. 切（或在另一浏览器窗口登录）admin，审核刚才的结果并写意见（1 分钟）
7. 切回 admin，「薪资水平预测」输入条件出结果（1 分钟）
8. 「角色权限分配」展示权限勾选，说明 RBAC（1 分钟）
9. 「系统操作日志」展示刚才所有动作都有记录（30 秒）

---

## 八、说明

- 数据库为 SQLite 单文件（`data/lagou.db`），换机器直接拷整个目录即可运行。
- 若需重置数据：删除 `data/lagou.db` 后重新执行 `python app.py seed dataset/lagou.csv`。
- 删除账号为逻辑删除（`status=2`），历史日志与业务数据保留，符合审计要求。
- 导出文件为 UTF-8 BOM 编码 CSV，Excel 双击打开不乱码。
