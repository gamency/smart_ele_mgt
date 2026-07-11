from flask import Blueprint, request, jsonify, current_app, render_template
from models import db, Room, MeterReading, SystemConfig
from utils.meter_processor import normalize_reading, validate_reading
from utils.ocr_client import scan_meter_image
from utils.llm_client import ark_meter_recognize
import uuid, os, base64
from datetime import datetime

bp = Blueprint('smart_meter', __name__, url_prefix='/api/smart')


# ========== 同步日志模型（定义在此） ==========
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
    # 新增字段：模型类型 & Token
    model_type = db.Column(db.String(20), default='ocr')
    input_tokens = db.Column(db.Integer)
    output_tokens = db.Column(db.Integer)
    total_tokens = db.Column(db.Integer)
    model_raw_text = db.Column(db.Text)

    room = db.relationship('Room', backref='sync_logs')


# ========== 获取当前模型配置 ==========
def get_current_model():
    config = SystemConfig.query.filter_by(config_key='meter_reading_model').first()
    return config.config_value if config else 'ocr'


# ========== 页面路由 ==========
@bp.route('/photo')
def photo():
    return render_template('smart_photo.html')


@bp.route('/review')
def review():
    return render_template('smart_review.html')


# ========== 后台管理：智能抄表记录（从 SmartSyncLog 查询） ==========
@bp.route('/admin/records')
def admin_records():
    room_id = request.args.get('room_id', type=int)
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    status_filter = request.args.get('status', 'all')
    page = request.args.get('page', 1, type=int)
    per_page = 20

    query = SmartSyncLog.query

    if room_id:
        query = query.filter(SmartSyncLog.room_id == room_id)
    if start_date:
        query = query.filter(SmartSyncLog.read_date >= datetime.strptime(start_date, '%Y-%m-%d').date())
    if end_date:
        query = query.filter(SmartSyncLog.read_date <= datetime.strptime(end_date, '%Y-%m-%d').date())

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

    # 统计
    total_count = SmartSyncLog.query.count()
    success_count = SmartSyncLog.query.filter(SmartSyncLog.status == 'success').count()
    error_count = SmartSyncLog.query.filter(SmartSyncLog.status == 'error').count()
    manual_count = SmartSyncLog.query.filter(SmartSyncLog.status == 'manual').count()

    ai_total = SmartSyncLog.query.filter(SmartSyncLog.source == 'ai').count()
    ai_success = SmartSyncLog.query.filter(SmartSyncLog.source == 'ai', SmartSyncLog.status == 'success').count()
    success_rate = round(ai_success / ai_total * 100, 1) if ai_total > 0 else 0

    return render_template('smart_admin_records.html',
                           records=records,
                           pagination=pagination,
                           rooms=rooms,
                           room_id=room_id,
                           start_date=start_date,
                           end_date=end_date,
                           status_filter=status_filter,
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
        if ',' in photo_base64:
            img_data = base64.b64decode(photo_base64.split(',')[1])
        else:
            img_data = base64.b64decode(photo_base64)

        filename = f"{batch_id}_{local_id}.jpg"
        upload_folder = current_app.config.get('UPLOAD_FOLDER', './uploads')
        os.makedirs(upload_folder, exist_ok=True)
        filepath = os.path.join(upload_folder, filename)

        with open(filepath, 'wb') as f:
            f.write(img_data)

        return f"uploads/{filename}"
    except Exception as e:
        print(f"保存照片失败: {e}")
        return None


def save_to_meter_readings(room_id, read_date, point_id, reading, source, photo_path, confidence, batch_id, time_label,
                           model_type='ocr', input_tokens=None, output_tokens=None, total_tokens=None, raw_text=None):
    """写入 meter_readings 表的公共函数（最终有效数据）"""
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
        existing.model_type = model_type
        existing.input_tokens = input_tokens
        existing.output_tokens = output_tokens
        existing.total_tokens = total_tokens
        existing.model_raw_text = raw_text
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
            time_label=time_label,
            model_type=model_type,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
            model_raw_text=raw_text
        )
        db.session.add(new_reading)
        db.session.flush()
        record_id = new_reading.id

    db.session.commit()
    return record_id


# ========== API：批量同步 ==========
@bp.route('/batch_sync', methods=['POST'])
def batch_sync():
    data = request.get_json()
    records = data.get('records', [])
    if not records:
        return jsonify({'error': '无记录'}), 400

    # 获取当前模型配置（前端也可能传递，但以数据库配置为准）
    current_model = get_current_model()
    print(f"[DEBUG] 当前识别模型: {current_model}")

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
            source='manual' if manual_reading is not None else 'ai',
            model_type=current_model
        )

        # 保存照片
        photo_path = save_photo(photo_base64, batch_id, local_id) if photo_base64 else None
        log_entry.photo_path = photo_path

        # 手动输入：直接采信
        if manual_reading is not None:
            reading = float(manual_reading)
            source = 'manual'
            confidence = None
            error = None
            raw_text = None
            input_tokens = None
            output_tokens = None
            total_tokens = None

            save_to_meter_readings(room_id, read_date, point_id, reading, source,
                                   photo_path, confidence, batch_id, time_label,
                                   model_type=current_model,
                                   input_tokens=input_tokens,
                                   output_tokens=output_tokens,
                                   total_tokens=total_tokens,
                                   raw_text=raw_text)

            log_entry.status = 'manual'
            log_entry.reading_value = reading
            log_entry.confidence = confidence
            log_entry.model_raw_text = raw_text
            log_entry.input_tokens = input_tokens
            log_entry.output_tokens = output_tokens
            log_entry.total_tokens = total_tokens

            result_item.update({'id': None, 'reading': reading, 'source': source, 'error': None})

        else:
            # ===== 识别流程 =====
            if not photo_path:
                log_entry.status = 'error'
                log_entry.error_msg = '照片保存失败'
                db.session.add(log_entry)
                db.session.commit()
                result_item['error'] = '照片保存失败'
                results.append(result_item)
                continue

            full_path = os.path.join(upload_folder, os.path.basename(photo_path))

            # 根据模型类型选择识别引擎
            if current_model == 'llm':
                # ----- 大模型识别 -----
                llm_result = ark_meter_recognize(full_path)
                if llm_result.get('success'):
                    reading = float(llm_result['reading'])
                    source = 'llm'
                    confidence = None
                    raw_text = llm_result.get('raw_text', '')
                    input_tokens = llm_result.get('input_tokens')
                    output_tokens = llm_result.get('output_tokens')
                    total_tokens = llm_result.get('total_tokens')
                    error = None

                    # 不再做位数校验（大模型已做语义理解），但可以记录警告
                    # 可选：校验读数是否在合理范围
                    room = Room.query.get(room_id)
                    if room and room.last_reading is not None:
                        diff = reading - room.last_reading
                        if diff < 0:
                            error = f"读数小于上月（{room.last_reading}），请确认"
                        elif room.last_reading > 0:
                            ratio = diff / room.last_reading
                            if ratio > 3:
                                error = f"用电量突增{ratio:.1f}倍，请确认"
                            elif ratio < 0.2 and diff > 0:
                                error = f"用电量突降{ratio:.1f}倍，请确认"
                else:
                    log_entry.status = 'error'
                    log_entry.error_msg = llm_result.get('error', '大模型识别失败')
                    log_entry.model_type = 'llm'
                    db.session.add(log_entry)
                    db.session.commit()
                    result_item['error'] = log_entry.error_msg
                    results.append(result_item)
                    continue
            else:
                # ----- OCR 识别（原有逻辑） -----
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
                if val_warning:
                    result_item['warning'] = val_warning
                    reading = validated_reading
                else:
                    reading = validated_reading

                source = 'ai'
                confidence = ocr_result.get('confidence', 0.8)
                error = None
                input_tokens = None
                output_tokens = None
                total_tokens = None

            # 写入 meter_readings
            record_id = save_to_meter_readings(
                room_id, read_date, point_id, reading, source,
                photo_path, confidence, batch_id, time_label,
                model_type=current_model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                total_tokens=total_tokens,
                raw_text=raw_text
            )

            # 更新日志（成功）
            log_entry.status = 'success'
            log_entry.reading_value = reading
            log_entry.confidence = confidence
            log_entry.model_raw_text = raw_text
            log_entry.input_tokens = input_tokens
            log_entry.output_tokens = output_tokens
            log_entry.total_tokens = total_tokens
            log_entry.room_id = room_id

            result_item.update({
                'id': record_id,
                'reading': reading,
                'source': source,
                'error': error,
                'model': current_model
            })

        db.session.add(log_entry)
        db.session.commit()
        results.append(result_item)

    return jsonify({'batch_id': batch_id, 'results': results})


# ========== API：确认提交（复核后提交） ==========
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


# ========== API：记录详情（从 SmartSyncLog 查询，展示原始记录） ==========
@bp.route('/record_detail/<int:record_id>')
def record_detail(record_id):
    record = SmartSyncLog.query.get_or_404(record_id)
    point_names = {0: '00:00', 10: '10:00', 12: '12:00', 15: '15:00', 18: '18:00', 21: '21:00', 24: '24:00'}

    room = Room.query.get(record.room_id)
    room_name = room.name if room else '未知房间'

    return jsonify({
        'room_name': room_name,
        'reading_date': record.read_date.strftime('%Y-%m-%d') if record.read_date else None,
        'point_name': point_names.get(record.point_id, str(record.point_id)),
        'time_label': record.time_label,
        'reading_value': record.reading_value,
        'source': record.source,
        'confidence': record.confidence,
        'batch_id': record.batch_id,
        'created_at': record.created_at.strftime('%Y-%m-%d %H:%M:%S') if record.created_at else None,
        'updated_at': None,
        'updated_by': None,
        'photo_path': record.photo_path,
        'photo_url': f"/{record.photo_path}" if record.photo_path else None,
        'status': record.status,
        'error_msg': record.error_msg,
        'raw_text': record.model_raw_text,
        'model_type': record.model_type,
        'input_tokens': record.input_tokens,
        'output_tokens': record.output_tokens,
        'total_tokens': record.total_tokens,
    })


# ========== API：更新读数（修改 meter_readings 中的最终数据） ==========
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