# -*- coding: utf-8 -*-
"""把已登录页面落成本地 HTML，供 headless 浏览器截图检查版式"""
import os, re, requests

BASE = "http://127.0.0.1:5000"
OUT = r"C:/Users/yuan/WorkBuddy/2026-11-10-21-55-05/lagou_system/preview"
os.makedirs(OUT, exist_ok=True)

s = requests.Session()
s.post(BASE + "/login", data={"username": "admin", "password": "Admin@123"})

pages = {
    "dashboard": "/",
    "datalist": "/data/list",
    "analysis_run": "/analysis/run/1" if s.get(BASE + "/analysis/run/1").status_code == 200 else "/analysis/filter",
    "predict": "/predict/run",
    "roles": "/user/roles",
    "trend": "/report/trend",
    "results": "/analysis/results",
    "clean": "/data/clean",
    "login": None,
}

for name, path in pages.items():
    if path is None:
        html = requests.get(BASE + "/login").text
    else:
        html = s.get(BASE + path).text
    # 静态资源指向本机服务，保证本地文件也能加载 CSS
    html = html.replace('href="/static', 'href="' + BASE + '/static')
    html = html.replace('src="/static', 'src="' + BASE + '/static')
    p = os.path.join(OUT, name + ".html")
    open(p, "w", encoding="utf-8").write(html)
    print("saved", p, len(html))
