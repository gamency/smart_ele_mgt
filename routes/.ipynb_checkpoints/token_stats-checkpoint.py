# routes/token_stats.py
from flask import Blueprint, request, jsonify
from models import db, MeterReading
from datetime import datetime, timedelta

bp = Blueprint('token_stats', __name__, url_prefix='/api/token')

@bp.route('/stats', methods=['GET'])
def get_token_stats():
    start_date = request.args.get('start')
    end_date = request.args.get('end')
    
    query = MeterReading.query.filter(MeterReading.model_type == 'llm')
    
    if start_date:
        query = query.filter(MeterReading.reading_date >= datetime.strptime(start_date, '%Y-%m-%d').date())
    if end_date:
        query = query.filter(MeterReading.reading_date <= datetime.strptime(end_date, '%Y-%m-%d').date())
    
    records = query.all()
    
    total_input = sum(r.input_tokens or 0 for r in records)
    total_output = sum(r.output_tokens or 0 for r in records)
    total_tokens = sum(r.total_tokens or 0 for r in records)
    total_count = len(records)
    
    return jsonify({
        'total_records': total_count,
        'total_input_tokens': total_input,
        'total_output_tokens': total_output,
        'total_tokens': total_tokens,
        'avg_tokens_per_record': round(total_tokens / total_count, 1) if total_count > 0 else 0
    })