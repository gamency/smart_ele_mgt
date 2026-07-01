import click
from flask.cli import with_appcontext
from datetime import datetime
from utils.calc import recalculate_from_date

def init_commands(app):
    @app.cli.command("recalc")
    @click.option("--room-id", type=int, required=True)
    @click.option("--from-date", default="2026-06-01")
    @with_appcontext
    def recalc(room_id, from_date):
        d = datetime.strptime(from_date, "%Y-%m-%d").date()
        recalculate_from_date(room_id, d)
        click.echo(f"房间 {room_id} 从 {from_date} 重新计算完成")