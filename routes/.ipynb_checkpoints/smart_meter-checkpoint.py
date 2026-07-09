from flask import Blueprint, request, jsonify, current_app, render_template
from models import db, Room, MeterReading
from utils.meter_processor import normalize_reading, validate_reading
from utils.ocr_client import scan_meter_image
import uuid, os, base64
from datetime import datetime

bp = Blueprint('smart_meter', __name__, url_prefix='/api/smart')

# ========== 页面路由 ==========
@bp.route('/photo')
def photo():
    return render_template('smart_photo.html')

@bp.route('/review')
def review():
    return render_template('smart_review.html')

@bp.route('/admin/records')
def admin_records():
    """智能抄表历史记录管理页面（包含成功和失败）"""
    # ... 原有的筛选参数获取代码保持不变 ...
    room_id = request.args.get('room_id', type=int)
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    status_filter = request.args.get('status', 'all')
    page = request.args.get('page', 1, type=int)
    per_page = 20

    # ===== 新增：构建基础查询（用于统计） =====
    base_query = SmartSyncLog.query

    if room_id:
        base_query = base_query.filter(SmartSyncLog.room_id == room_id)
    if start_date:
        base_query = base_query.filter(SmartSyncLog.read_date >= datetime.strptime(start_date, '%Y-%m-%d').date())
    if end_date:
        base_query = base_query.filter(SmartSyncLog.read_date <= datetime.strptime(end_date, '%Y-%m-%d').date())

    # ===== 新增：统计各状态数量 =====
    total_count = base_query.count()
    success_count = base_query.filter(SmartSyncLog.status == 'success').count()
    error_count = base_query.filter(SmartSyncLog.status == 'error').count()
    manual_count = base_query.filter(SmartSyncLog.status == 'manual').count()
    
    # 计算成功率（只统计 AI 识别，不包括手动输入）
    ai_total = base_query.filter(SmartSyncLog.source == 'ai').count()
    ai_success = base_query.filter(SmartSyncLog.source == 'ai', SmartSyncLog.status == 'success').count()
    success_rate = round(ai_success / ai_total * 100, 1) if ai_total > 0 else 0

    # ===== 原有分页查询（应用筛选条件） =====
    query = base_query
    if status_filter == 'success':
        query = query.filter(SmartSyncLog.status == 'success')
    elif status_filter == 'error':
        query = query.filter(SmartSyncLog.status == 'error')
    elif status_filter == 'manual':
        query = query.filter(SmartSyncLog.status == 'manual')

    pagination = query.order_by(SmartSyncLog.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    records = pagination.items
    rooms = Room.query.filter_by(status='active').order_by(Room.floor, Room.sort_order).all()

    # ===== 修改：传递统计数据到模板 =====
    return render_template('smart_admin_records.html',
                         records=records,
                         pagination=pagination,
                         rooms=rooms,
                         room_id=room_id,
                         start_date=start_date,
                         end_date=end_date,
                         status_filter=status_filter,
                         # ===== 新增统计变量 =====
                         total_count=total_count,
                         success_count=success_count,
                         error_count=error_count,
                         manual_count=manual_count,
                         success_rate=success_rate)

# ========== API：获取房间列表 ==========
@bp.route('/rooms', methods=['GET'])
def get_rooms():
    rooms = Room.query.filter_by(status='active').order_by(Room.floor, Room.sort_order).all()
    return jsonify([{
        'id': r.id,
        'name': r.name,
        'floor': r.floor,
        'room_type': r.room_type,
        'meter_type': r.meter_type,
        'last_reading': r.last_reading,
        'last_reading_date': r.last_reading_date.strftime('%Y-%m-%d') if r.last_reading_date else None,
        'price_per_kwh': r.price_per_kwh
    } for r in rooms])

# ========== 辅助函数：保存照片 ==========
def save_photo(photo_base64, batch_id, local_id):
    """保存照片到服务器，返回可访问的URL路径"""
    if not photo_base64:
        return None
    
    try:
        # 移除 data:image/jpeg;base64, 前缀
        if ',' in photo_base64:
            img_data = base64.b64decode(photo_base64.split(',')[1])
        else:
            img_data = base64.b64decode(photo_base64)
        
        # 创建文件名
        filename = f"{batch_id}_{local_id}.jpg"
        
        # 确保上传目录存在
        upload_folder = current_app.config.get('UPLOAD_FOLDER', './uploads')
        os.makedirs(upload_folder, exist_ok=True)
        
        filepath = os.path.join(upload_folder, filename)
        
        # 写入文件
        with open(filepath, 'wb') as f:
            f.write(img_data)
        
        # 返回相对路径（用于数据库存储和前端访问）
        return f"uploads/{filename}"
    except Exception as e:
        print(f"保存照片失败: {e}")
        return None

# ========== 新增：同步日志模型（临时定义，后续可移入 models.py） ==========
class SmartSyncLog(db.Model):
    __tablename__ = 'smart_sync_logs'
    id = db.Column(db.Integer, primary_key=True)
    batch_id = db.Column(db.String(36), nullable=False)
    local_id = db.Column(db.String(50), nullable=False)
    room_id = db.Column(db.Integer, db.ForeignKey('rooms.id'), nullable=False)
    read_date = db.Column(db.Date, nullable=False)
    point_id = db.Column(db.Integer)
    time_label = db.Column(db.String(20))
    photo_path = db.Column(db.String(200))
    source = db.Column(db.String(20), default='ai')
    status = db.Column(db.String(20), nullable=False)  # 'success' / 'error' / 'manual'
    reading_value = db.Column(db.Float)
    error_msg = db.Column(db.String(500))
    raw_text = db.Column(db.String(200))
    confidence = db.Column(db.Float)
    created_at = db.Column(db.DateTime, default=datetime.now)
    
    room = db.relationship('Room', backref='sync_logs')

# ========== API：批量同步 ==========
# ========== 修改后的 batch_sync ==========
@bp.route('/batch_sync', methods=['POST'])
def batch_sync():
    data = request.get_json()
    records = data.get('records', [])
    if not records:
        return jsonify({'error': '无记录'}), 400

    batch_id = str(uuid.uuid4())
    results = []
    upload_folder = current_app.config.get('UPLOAD_FOLDER', './uploads')
    os.makedirs(upload_folder, exist_ok=True)

    for rec in records:
        local_id = rec.get('local_id')
        room_id = rec.get('room_id')
        read_date = datetime.strptime(rec['read_date'], '%Y-%m-%d').date()
        point_id = rec.get('point_id')
        time_label = rec.get('time_label')
        manual_reading = rec.get('manual_reading')
        photo_base64 = rec.get('photo_base64')

        result_item = {'local_id': local_id}
        
        # 初始化日志记录
        log_entry = SmartSyncLog(
            batch_id=batch_id,
            local_id=local_id,
            room_id=room_id,
            read_date=read_date,
            point_id=point_id,
            time_label=time_label,
            source='manual' if manual_reading is not None else 'ai'
        )

        # 保存照片（无论成功失败都存）
        photo_path = save_photo(photo_base64, batch_id, local_id) if photo_base64 else None
        log_entry.photo_path = photo_path

        # 手动输入：直接采信
        if manual_reading is not None:
            reading = float(manual_reading)
            source = 'manual'
            confidence = None
            error = None
            
            # 写入 meter_readings
            save_to_meter_readings(room_id, read_date, point_id, reading, source, photo_path, confidence, batch_id, time_label)
            
            log_entry.status = 'manual'
            log_entry.reading_value = reading
            log_entry.confidence = confidence
            
            result_item.update({'id': None, 'reading': reading, 'source': source, 'error': None})

        else:
            # OCR 流程
            if not photo_path:
                log_entry.status = 'error'
                log_entry.error_msg = '照片保存失败'
                db.session.add(log_entry)
                db.session.commit()
                result_item['error'] = '照片保存失败'
                results.append(result_item)
                continue

            full_path = os.path.join(upload_folder, os.path.basename(photo_path))
            
            # OCR识别
            ocr_result = scan_meter_image(full_path)
            if not ocr_result['success']:
                log_entry.status = 'error'
                log_entry.error_msg = ocr_result['error']
                db.session.add(log_entry)
                db.session.commit()
                result_item['error'] = ocr_result['error']
                results.append(result_item)
                continue

            raw_text = ocr_result['text']
            log_entry.raw_text = raw_text

            room = Room.query.get(room_id)
            if not room:
                log_entry.status = 'error'
                log_entry.error_msg = '房间不存在'
                db.session.add(log_entry)
                db.session.commit()
                result_item['error'] = '房间不存在'
                results.append(result_item)
                continue

            # 规整读数
            reading, norm_error = normalize_reading(raw_text, room.meter_type)
            if norm_error:
                log_entry.status = 'error'
                log_entry.error_msg = norm_error
                db.session.add(log_entry)
                db.session.commit()
                result_item['error'] = norm_error
                result_item['raw_text'] = raw_text
                results.append(result_item)
                continue

            # 校验读数
            validated_reading, val_warning = validate_reading(reading, room_id, read_date)
            if val_warning and '确认' in val_warning:
                # 有警告但不阻断，记录警告信息
                result_item['warning'] = val_warning
                reading = validated_reading
            else:
                reading = validated_reading
            # validated_reading, val_error = validate_reading(reading, room_id, read_date)
            # if val_error:
            #     log_entry.status = 'error'
            #     log_entry.error_msg = val_error
            #     db.session.add(log_entry)
            #     db.session.commit()
            #     result_item['error'] = val_error
            #     result_item['raw_text'] = raw_text
            #     results.append(result_item)
            #     continue

            reading = validated_reading
            source = 'ai'
            confidence = ocr_result.get('confidence', 0.8)
            error = None

            # 写入 meter_readings
            record_id = save_to_meter_readings(room_id, read_date, point_id, reading, source, photo_path, confidence, batch_id, time_label)

            # 记录成功日志
            log_entry.status = 'success'
            log_entry.reading_value = reading
            log_entry.confidence = confidence
            log_entry.room_id = room_id
            
            result_item.update({'id': record_id, 'reading': reading, 'source': source, 'error': None})

        db.session.add(log_entry)
        db.session.commit()
        results.append(result_item)

    return jsonify({'batch_id': batch_id, 'results': results})

def save_to_meter_readings(room_id, read_date, point_id, reading, source, photo_path, confidence, batch_id, time_label):
    """写入 meter_readings 表的公共函数"""
    existing = MeterReading.query.filter_by(
        room_id=room_id,
        reading_date=read_date,
        point_id=point_id
    ).first()

    if existing:
        existing.reading_value = reading
        existing.updated_at = datetime.now()
        existing.updated_by = f'smart_{source}'
        existing.source = source
        if photo_path:
            existing.photo_path = photo_path
        existing.confidence = confidence
        existing.batch_id = batch_id
        existing.time_label = time_label
        db.session.add(existing)
        record_id = existing.id
    else:
        new_reading = MeterReading(
            room_id=room_id,
            reading_date=read_date,
            point_id=point_id,
            reading_value=reading,
            updated_by=f'smart_{source}',
            source=source,
            photo_path=photo_path,
            confidence=confidence,
            batch_id=batch_id,
            time_label=time_label
        )
        db.session.add(new_reading)
        db.session.flush()
        record_id = new_reading.id
    
    db.session.commit()
    return record_id
# ========== API：确认提交 ==========
@bp.route('/confirm_batch', methods=['POST'])
def confirm_batch():
    data = request.get_json()
    batch_id = data.get('batch_id')
    confirmations = data.get('confirmations', [])
    
    if not batch_id or not confirmations:
        return jsonify({'error': '参数缺失'}), 400

    for item in confirmations:
        record_id = item.get('id')
        reading = item.get('reading')
        if record_id is None or reading is None:
            continue
        
        record = MeterReading.query.get(record_id)
        if record:
            record.reading_value = float(reading)
            record.updated_at = datetime.now()
            record.updated_by = 'smart_confirmed'
            room = Room.query.get(record.room_id)
            if room:
                room.last_reading = float(reading)
                room.last_reading_date = record.reading_date
    
    db.session.commit()
    return jsonify({'status': 'ok'})

# ========== API：记录详情 ==========
@bp.route('/record_detail/<int:record_id>')
def record_detail(record_id):
    record = MeterReading.query.get_or_404(record_id)
    point_names = {0:'00:00', 10:'10:00', 12:'12:00', 15:'15:00', 18:'18:00', 21:'21:00', 24:'24:00'}
    return jsonify({
        'room_name': record.room.name,
        'reading_date': record.reading_date.strftime('%Y-%m-%d'),
        'point_name': point_names.get(record.point_id, str(record.point_id)),
        'time_label': record.time_label,
        'reading_value': record.reading_value,
        'source': record.source,
        'confidence': record.confidence,
        'batch_id': record.batch_id,
        'created_at': record.created_at.strftime('%Y-%m-%d %H:%M:%S') if record.created_at else None,
        'updated_at': record.updated_at.strftime('%Y-%m-%d %H:%M:%S') if record.updated_at else None,
        'updated_by': record.updated_by,
        'photo_path': record.photo_path,
        'photo_url': f"/{record.photo_path}" if record.photo_path else None
    })

# ========== API：更新读数 ==========
@bp.route('/update_reading', methods=['POST'])
def update_reading():
    data = request.get_json()
    record_id = data.get('record_id')
    reading = data.get('reading')
    if not record_id or reading is None:
        return jsonify({'error': '参数缺失'}), 400
    
    record = MeterReading.query.get(record_id)
    if not record:
        return jsonify({'error': '记录不存在'}), 404
    
    record.reading_value = float(reading)
    record.updated_at = datetime.now()
    record.updated_by = 'admin_manual'
    db.session.commit()
    
    return jsonify({'status': 'ok'})