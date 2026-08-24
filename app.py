from flask import Flask
from config import Config
from models import db, MeterPoint
from utils.display import display_floor, display_floor_short
import os

def create_app():
    # 获取当前文件所在目录的绝对路径
    base_dir = os.path.dirname(os.path.abspath(__file__))

    app = Flask(__name__,
                template_folder=os.path.join(base_dir, 'templates'),
                static_folder=os.path.join(base_dir, 'static'))
    app.config.from_object(Config)

    db.init_app(app)

    with app.app_context():
        db.create_all()
        init_meter_points()

    # 直接从子模块导入蓝图并注册
    from routes.main import bp as main_bp
    from routes.room import bp as room_bp
    from routes.entry import bp as entry_bp
    from routes.admin import bp as admin_bp
    from routes.reconciliation import bp as recon_bp  # 新增对账路由
    from routes.smart_meter import bp as smart_bp
    from routes.model_config import bp as model_config_bp
    from routes.water_meter import bp as water_meter_bp   # 新增
    from routes.tenancy import bp as tenancy_bp
    from routes.billing import bp as billing_bp
    from routes.financial import bp as financial_bp
    from routes.expenses import bp as expenses_bp
    from routes.electric import bp as electric_bp
    from routes.water import bp as water_bp
    # from routes.tenancy import get_tenancy_status
    from routes.setup import bp as setup_bp
    from routes.deposit import bp as deposit_bp
    from routes.wiki import bp as wiki_bp
    # from routes.assistant import bp as assistant_bp
    from agent.api import bp as assistant_bp
    from routes.chat import bp as chat_bp
    from routes.prompts import bp as prompts_bp
    from routes.agent_admin import bp as agent_admin_bp

    
    app.register_blueprint(smart_bp)
    app.config['UPLOAD_FOLDER'] = os.path.join(os.path.dirname(__file__), 'uploads')

    app.register_blueprint(main_bp)
    app.register_blueprint(room_bp)
    app.register_blueprint(entry_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(recon_bp)  # 注册对账蓝图
    app.register_blueprint(model_config_bp)
    app.register_blueprint(water_meter_bp)   # 新增
    app.register_blueprint(tenancy_bp)
    app.register_blueprint(billing_bp)
    app.register_blueprint(financial_bp)
    app.register_blueprint(expenses_bp)
    app.register_blueprint(electric_bp)
    app.register_blueprint(water_bp)
    app.register_blueprint(setup_bp)
    app.register_blueprint(deposit_bp)
    app.register_blueprint(wiki_bp)
    # app.register_blueprint(assistant_bp)
    app.register_blueprint(assistant_bp)
    app.register_blueprint(chat_bp)
    app.register_blueprint(prompts_bp)
    app.register_blueprint(agent_admin_bp)



    return app

def init_meter_points():
    """初始化7个固定抄表点位"""
    if MeterPoint.query.first():
        return

    points = [
        (1, '00:00', 1), (2, '10:00', 2), (3, '12:00', 3),
        (4, '15:00', 4), (5, '18:00', 5), (6, '21:00', 6), (7, '24:00', 7)
    ]
    for pid, name, sort in points:
        db.session.add(MeterPoint(id=pid, point_name=name, sort_order=sort))
    db.session.commit()

app = create_app()
from flask import send_from_directory

# @app.route('/uploads/<path:filename>')
# def uploaded_file(filename):
#     return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

# from apscheduler.schedulers.background import BackgroundScheduler
# from routes.billing import generate_bills_for_month

# def scheduled_bill_generation():
#     with app.app_context():
#         today = datetime.now().date()
#         # 每月1号生成当月账单
#         if today.day == 1:
#             generate_bills_for_month(today.year, today.month)

# scheduler = BackgroundScheduler()
# scheduler.add_job(func=scheduled_bill_generation, trigger='cron', day=1, hour=2, minute=0)
# scheduler.start()

@app.route('/uploads/<path:filename>')
def uploaded_file(filename):
    upload_folder = app.config.get('UPLOAD_FOLDER', './uploads')
    return send_from_directory(upload_folder, filename)

@app.context_processor
def utility_processor():
    return {
        'display_floor': display_floor,
        'display_floor_short': display_floor_short,
    }
    

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
