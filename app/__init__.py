import os

from dotenv import load_dotenv
from flask import Flask

from config import get_config
from .extensions import db, migrate, login_manager, babel
from sqlalchemy import inspect, text


def create_app():
    # 加载 .env
    env_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env")
    if os.path.exists(env_path):
        load_dotenv(env_path)

    # 模板和静态文件目录指向项目根下的 templates/ 和 static/
    app = Flask(
        __name__,
        instance_relative_config=True,
        template_folder=os.path.join(os.path.dirname(__file__), "..", "templates"),
        static_folder=os.path.join(os.path.dirname(__file__), "..", "static"),
    )
    app.config.from_object(get_config())

    # 确保 instance 目录存在
    try:
        os.makedirs(app.instance_path, exist_ok=True)
    except OSError:
        pass

    # 初始化扩展
    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    babel.init_app(app)

    # 确保上传目录存在
    upload_folder = app.config.get("UPLOAD_FOLDER")
    if upload_folder:
        try:
            os.makedirs(upload_folder, exist_ok=True)
        except OSError:
            pass

    # 确保数据库表存在（MVP：自动创建，而不是要求手动运行迁移命令）
    with app.app_context():
        from . import models  # noqa: F401
        db.create_all()

        # 轻量级自动迁移：确保 Booking 表存在 image_paths 列（用于保存参考图片）
        try:
            inspector = inspect(db.engine)
            columns = [col["name"] for col in inspector.get_columns("booking")]
            if "image_paths" not in columns:
                db.session.execute(text("ALTER TABLE booking ADD COLUMN image_paths TEXT"))
                db.session.commit()
        except Exception:  # noqa: BLE001
            # 自动迁移失败时忽略，避免影响应用启动（此时图片功能可能不可用）
            pass

        # 轻量级国际化：将默认中文服务名称迁移为英文，方便海外 nail tech 使用
        try:
            from .models import ServiceType  # type: ignore

            name_map = {
                "单色": "Solid color",
                "本甲款式": "Gel design",
                "延长款式": "Extension set",
            }
            updated = 0
            for cn, en in name_map.items():
                rows = ServiceType.query.filter_by(name=cn).all()
                for row in rows:
                    row.name = en
                    updated += 1
            if updated:
                db.session.commit()
        except Exception:  # noqa: BLE001
            # 如果迁移失败，不影响应用启动；老数据仍然可以在后台手动修改名称
            pass

    # 注册蓝图
    from .routes.auth import auth_bp
    from .routes.booking import booking_bp
    from .routes.dashboard import dashboard_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(booking_bp)
    app.register_blueprint(dashboard_bp)

    return app

