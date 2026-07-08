from flask import Blueprint, request, jsonify, current_app
from models import db, Room, SmartReading
from utils.meter_processor import normalize_reading, validate_reading
from utils.ocr_client import scan_meter_image
import uuid, os, base64
from datetime import datetime
from flask import render_template  # 确保顶部已导入

bp = Blueprint('smart_meter', __name__, url_prefix='/api/smart')

# ========== 页面路由 ==========
@bp.route('/photo')
def photo():
    return render_template('smart_photo.html')

@bp.route('/review')
def review():
    return render_template('smart_review.html')

@bp.route('/rooms', methods=['GET'])
def get_rooms():
    """返回所有房间信息（用于前端缓存）"""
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
        read_time = rec.get('read_time')
        time_label = rec.get('time_label')
        manual_reading = rec.get('manual_reading')
        photo_base64 = rec.get('photo_base64')
        status = rec.get('status')  # 'pending_ocr' or 'manual_confirmed'

        result_item = {'local_id': local_id}

        # 手动确认：直接采信
        if status == 'manual_confirmed' and manual_reading is not None:
            reading = float(manual_reading)
            source = 'manual'
            photo_path = None
            confidence = None
            error = None
        else:
            # OCR 流程
            if not photo_base64:
                result_item['error'] = '缺少照片'
                results.append(result_item)
                continue

            # 保存图片到服务器
            try:
                img_data = base64.b64decode(photo_base64.split(',')[1])
                filename = f"{batch_id}_{local_id}.jpg"
                filepath = os.path.join(upload_folder, filename)
                with open(filepath, 'wb') as f:
                    f.write(img_data)
                photo_path = filepath
            except Exception as e:
                result_item['error'] = f'图片保存失败：{str(e)}'
                results.append(result_item)
                continue

            # OCR识别
            ocr_result = scan_meter_image(filepath)
            if not ocr_result['success']:
                result_item['error'] = ocr_result['error']
                results.append(result_item)
                continue

            raw_text = ocr_result['text']
            room = Room.query.get(room_id)
            if not room:
                result_item['error'] = '房间不存在'
                results.append(result_item)
                continue

            # 规整读数
            reading, norm_error = normalize_reading(raw_text, room.meter_type)
            if norm_error:
                result_item['error'] = norm_error
                result_item['raw_text'] = raw_text
                results.append(result_item)
                continue

            # 校验读数
            validated_reading, val_error = validate_reading(reading, room_id, read_date)
            if val_error:
                result_item['error'] = val_error
                result_item['raw_text'] = raw_text
                results.append(result_item)
                continue

            reading = validated_reading
            source = 'ai'
            confidence = ocr_result.get('confidence', 0)  # 目前未返回，可扩展
            error = None

        # 创建 SmartReading 记录（未确认）
        new_reading = SmartReading(
            room_id=room_id,
            reading=reading,
            read_date=read_date,
            read_time=read_time,
            time_label=time_label,
            source=source,
            photo_path=photo_path,
            confidence=confidence,
            batch_id=batch_id,
            confirmed=False
        )
        db.session.add(new_reading)
        db.session.flush()  # 获得id

        result_item.update({
            'id': new_reading.id,
            'reading': reading,
            'source': source,
            'error': error
        })
        results.append(result_item)

    db.session.commit()
    return jsonify({'batch_id': batch_id, 'results': results})

@bp.route('/confirm_batch', methods=['POST'])
def confirm_batch():
    data = request.get_json()
    batch_id = data.get('batch_id')
    confirmations = data.get('confirmations', [])
    if not batch_id or not confirmations:
        return jsonify({'error': '参数缺失'}), 400

    for item in confirmations:
        rec_id = item.get('id')
        reading = item.get('reading')
        if rec_id is None or reading is None:
            continue
        smart = SmartReading.query.get(rec_id)
        if smart and not smart.confirmed:
            smart.reading = float(reading)
            smart.confirmed = True
            # 更新房间的 last_reading
            room = Room.query.get(smart.room_id)
            if room:
                room.last_reading = smart.reading
                room.last_reading_date = smart.read_date
    db.session.commit()
    return jsonify({'status': 'ok'})