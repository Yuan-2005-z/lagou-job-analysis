# -*- coding: utf-8 -*-
"""基于互联网招聘数据的岗位需求分析与薪资预测系统  应用入口

用法：
    python app.py                启动 Web 服务（默认 5000 端口）
    python app.py init           初始化数据库（建表 + 种子数据）
    python app.py seed <csv>     初始化数据库并导入一份 CSV 数据集
"""
import os
import sys
import threading
import webbrowser

from flask import Flask, render_template, request

import db
from config import Config, DB_PATH
from core.auth import current_user, has_perm


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    # 模板改动即时生效，避免每次改页面都要重启服务
    app.config["TEMPLATES_AUTO_RELOAD"] = True
    app.jinja_env.auto_reload = True
    db.init_app(app)

    # 蓝图注册：对应功能层次图六个一级模块 + 认证
    from blueprints.auth_routes import bp as auth_bp
    from blueprints.user_routes import bp as user_bp
    from blueprints.data_routes import bp as data_bp
    from blueprints.analysis_routes import bp as analysis_bp
    from blueprints.predict_routes import bp as predict_bp
    from blueprints.report_routes import bp as report_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(user_bp)
    app.register_blueprint(data_bp)
    app.register_blueprint(analysis_bp)
    app.register_blueprint(predict_bp)
    app.register_blueprint(report_bp)

    # 模板全局变量：侧边栏按权限渲染
    @app.context_processor
    def inject_globals():
        return {"user": current_user(), "has_perm": has_perm,
                "app_name": "岗位需求分析与薪资预测系统"}

    @app.template_filter("dt")
    def fmt_dt(s):
        return (s or "")[:19].replace("T", " ")

    @app.errorhandler(403)
    def e403(e):
        return render_template("common/error.html", code=403,
                               msg="没有访问该页面的权限"), 403

    @app.errorhandler(404)
    def e404(e):
        return render_template("common/error.html", code=404,
                               msg="页面不存在或数据已被删除"), 404

    @app.errorhandler(500)
    def e500(e):
        return render_template("common/error.html", code=500,
                               msg="服务器内部错误，请查看控制台日志"), 500

    return app


def main():
    args = sys.argv[1:]
    if args and args[0] == "init":
        db.init_db(force=True)
        print(f"[OK] 数据库已初始化：{DB_PATH}")
        print("     默认账号 admin / Admin@123")
        return

    if args and args[0] == "seed":
        from core.etl import import_csv
        db.init_db(force=True)
        csv_path = args[1] if len(args) > 1 else r"C:/Users/yuan/Downloads/chrome/拉勾招聘.csv"
        print(f"[..] 初始化数据库并导入 {csv_path}")
        app = create_app()
        with app.app_context():
            stats = import_csv(csv_path, os.path.basename(csv_path), 1)
        print(f"[OK] 导入完成：总行 {stats['total']}，入库 {stats['inserted']}，"
              f"重复 {stats['duplicated']}，异常 {stats['invalid']}")
        return

    if not os.path.exists(DB_PATH):
        db.init_db()
        print("[OK] 首次启动，数据库已自动初始化")

    app = create_app()
    print("=" * 62)
    print(" 岗位需求分析与薪资预测系统  http://127.0.0.1:5000")
    print(" 账号：admin/Admin@123（管理员）  user/User@123（普通用户）")
    print("=" * 62)

    # 服务绑定端口后再打开浏览器：serve 线程先起，主线程稍后拉起浏览器，
    # 避免 bat 里先 start 浏览器、Flask 还没 bind 导致的"无法访问此网站"
    if "--no-browser" not in args:
        threading.Timer(2.0, lambda: webbrowser.open("http://127.0.0.1:5000")).start()

    app.run(host="0.0.0.0", port=5000, debug=False, threaded=True)


if __name__ == "__main__":
    main()
