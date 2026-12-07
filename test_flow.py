# -*- coding: utf-8 -*-
"""业务流程测试：普通用户跑业务全流程，管理员负责审核与系统管理"""
import re
import time
import requests

BASE = "http://127.0.0.1:5000"


def new_session(user, pwd):
    s = requests.Session()
    r = s.post(BASE + "/login", data={"username": user, "password": pwd}, allow_redirects=False)
    assert r.status_code == 302, f"{user} 登录失败"
    return s


flags = []


def step(name, ok, extra=""):
    print(f"{'[PASS]' if ok else '[FAIL]'} {name} {extra}")
    flags.append(bool(ok))


print("=" * 72)
admin = new_session("admin", "Admin@123")
user = new_session("user", "User@123")

# ---------- 1. 普通用户：导入页可访问 ----------
r = user.get(BASE + "/data/import")
step("普通用户进入岗位数据导入", r.status_code == 200 and "上传数据集" in r.text)

# ---------- 2. 普通用户：训练模型 ----------
t0 = time.time()
r = user.post(BASE + "/predict/train", data={
    "model_name": "答辩演示模型", "algo": "RandomForest", "train_ratio": "0.8",
    "features": ["city", "edu_level", "work_year", "big_category", "category",
                 "company_size", "industry", "finance_stage"],
    "p_n_estimators": "120", "p_max_depth": "16",
}, allow_redirects=True)
step("普通用户训练预测模型", "训练完成" in r.text, f"耗时 {time.time()-t0:.1f}s")

rp = user.get(BASE + "/predict/run")
mid = re.search(r'<option value="(\d+)"[^>]*>\s*#\d+ 答辩演示模型', rp.text) \
      or re.search(r'<option value="(\d+)"', rp.text)
model_id = int(mid.group(1)) if mid else 1
print("       使用模型 ID:", model_id)

# ---------- 3. 普通用户：薪资预测 ----------
r = user.post(BASE + "/predict/run", data={
    "model_id": model_id, "city": "北京", "edu_level": "本科", "work_year": "3-5年",
    "big_category": "后端开发", "category": "Java", "company_size": "2000人以上",
    "industry": "科技金融", "finance_stage": "上市公司",
}, allow_redirects=True)
ok = "预测月薪" in r.text and "待审核" in r.text
val = re.search(r"([\d.]+)<span[^>]*>k</span>", r.text)
step("普通用户薪资预测", ok, f"预测值 {val.group(1)}k" if val else "")

# ---------- 4. 普通用户：分析规则 -> 执行 -> 存档 ----------
r = user.post(BASE + "/analysis/rules", data={
    "rule_name": "答辩演示_城市薪资对比", "dim_field": "city", "metric": "avg_salary",
    "top_n": "8", "city": ["北京", "上海", "深圳", "广州"], "edu_level": ["本科"],
}, allow_redirects=True)
step("普通用户设置分析规则并执行", "答辩演示_城市薪资对比" in r.text and "结果明细" in r.text)

rid = re.search(r'name="rule_id" value="(\d+)"', r.text)
title = "答辩演示结果_城市薪资对比"
r = user.post(BASE + "/analysis/save-result", data={
    "title": title, "dim_field": "city", "metric": "avg_salary",
    "top_n": "8", "rule_id": rid.group(1) if rid else "1",
    "filters": '{"city":["北京","上海","深圳","广州"],"edu_level":["本科"]}',
}, allow_redirects=True)
step("普通用户记录分析结果", "待审核" in r.text and title in r.text)
arid = re.search(r"/analysis/result/(\d+)", r.text)
aid = int(arid.group(1)) if arid else 1

# ---------- 5. 普通用户无审核权限 ----------
r = user.post(BASE + "/analysis/audit", data={
    "result_id": aid, "status": "已通过", "remark": "越权尝试"}, allow_redirects=False)
step("普通用户不能审核分析结果", r.status_code == 302)

# ---------- 6. 管理员审核 ----------
r = admin.post(BASE + "/analysis/audit", data={
    "result_id": aid, "status": "已通过", "remark": "口径正确，数据可信，同意归档"}, allow_redirects=True)
step("管理员审核分析结果", "已通过" in r.text)

# ---------- 7. 普通用户反馈 ----------
r = user.post(BASE + "/analysis/feedback", data={
    "result_id": aid, "content": "建议补充新一线城市对比", "rating": "5"}, allow_redirects=True)
step("普通用户提交反馈", "建议补充新一线城市" in r.text)

# ---------- 8. 导出 ----------
r = user.post(BASE + "/report/export", data={"kind": "trend"}, allow_redirects=True)
cd = r.headers.get("Content-Disposition", "")
step("普通用户导出统计报表", r.status_code == 200 and ".csv" in cd)

r = user.post(BASE + "/report/export", data={"kind": "jobs", "city": ["北京"]}, allow_redirects=True)
cd = r.headers.get("Content-Disposition", "")
step("普通用户导出岗位明细", r.status_code == 200 and ".csv" in cd and len(r.content) > 1000,
     f"{len(r.content)} bytes")

# ---------- 9. 异常数据修正 ----------
r = user.get(BASE + "/data/abnormal?status=待修正")
jid = re.search(r'name="job_id" value="(\d+)"', r.text)
if jid:
    r = user.post(BASE + "/data/fix", data={
        "job_id": jid.group(1), "field": "salary_min", "value": "12"}, allow_redirects=True)
    step("普通用户修正异常数据", "修正已保存" in r.text, f"job_id={jid.group(1)}")
else:
    step("普通用户修正异常数据", False, "未找到待修正记录")

# ---------- 10. 清洗重跑 ----------
r = user.post(BASE + "/data/clean", data={"rule_1": "on", "rule_2": "on", "rule_3": "on",
                                          "rule_4": "on", "rule_5": "on"}, allow_redirects=True)
step("普通用户执行数据清洗", "本次清洗执行结果" in r.text)

# ---------- 11. 权限隔离：管理类页面 ----------
for path, name in [("/user/roles", "角色权限分配"), ("/user/list", "用户管理"),
                   ("/report/logs", "操作日志")]:
    r = user.get(BASE + path, allow_redirects=False)
    step(f"普通用户被拦截：{name}", r.status_code == 302, f"HTTP {r.status_code}")

r = admin.get(BASE + "/user/roles", allow_redirects=False)
step("管理员可访问角色权限分配", r.status_code == 200)

# 未登录
anon = requests.Session()
r = anon.get(BASE + "/data/list", allow_redirects=False)
step("未登录访问被拦截", r.status_code == 302 and "/login" in r.headers.get("Location", ""))

# ---------- 12. 注册 / 登录 / 注销 ----------
name = f"stu{int(time.time()) % 100000}"
reg = requests.Session()
r = reg.post(BASE + "/register", data={
    "username": name, "password": "Test@123", "password2": "Test@123",
    "real_name": "测试学生", "email": "", "phone": ""}, allow_redirects=True)
step("用户注册", "注册成功" in r.text, name)

r = reg.post(BASE + "/login", data={"username": name, "password": "Test@123"}, allow_redirects=False)
step("新用户登录", r.status_code == 302)

r = reg.post(BASE + "/user/cancel", data={"password": "Test@123"}, allow_redirects=True)
step("账号注销", "账号已注销" in r.text)

r = requests.Session().post(BASE + "/login", data={"username": name, "password": "Test@123"},
                            allow_redirects=True)
step("注销后禁止登录", "已注销" in r.text)

print("=" * 72)
print(f"通过 {sum(flags)} / {len(flags)} 项")
