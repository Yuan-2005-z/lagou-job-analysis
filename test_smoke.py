# -*- coding: utf-8 -*-
"""冒烟测试：登录后遍历全部页面与关键操作，输出 HTTP 状态与异常"""
import re, sys, time
import requests

BASE = "http://127.0.0.1:5000"
S = requests.Session()

def login(u, p):
    r = S.post(BASE + "/login", data={"username": u, "password": p}, allow_redirects=False)
    return r.status_code, r.headers.get("Location")

def get(path):
    try:
        r = S.get(BASE + path, timeout=90)
        return r.status_code, len(r.text)
    except Exception as e:
        return "ERR", str(e)[:80]

print("== 登录 ==")
print("admin  :", login("admin", "Admin@123"))

pages = [
    "/", "/user/profile", "/user/list", "/user/roles",
    "/data/import", "/data/list", "/data/clean", "/data/abnormal",
    "/data/abnormal?status=异常", "/data/list?city=北京&keyword=java",
    "/analysis/rules", "/analysis/filter", "/analysis/results",
    "/predict/models", "/predict/run", "/predict/records",
    "/report/trend", "/report/trend?dim=big_category", "/report/logs",
]
print("\n== 页面 ==")
bad = 0
for p in pages:
    code, n = get(p)
    flag = "OK " if code == 200 else "!! "
    if code != 200:
        bad += 1
    print(f"{flag}{p:42s} {code}  {n}")

# 详情页：取一条 job
r = S.get(BASE + "/data/list?per=1")
m = re.search(r"/data/detail/(\d+)", r.text)
if m:
    print("\n== 详情 ==", get("/data/detail/" + m.group(1)))

print("\n失败页面数:", bad)
