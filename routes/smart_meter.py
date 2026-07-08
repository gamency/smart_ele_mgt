from flask import Blueprint, request, jsonify, current_app, render_template
from models import db, Room, MeterReading, MeterPoint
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

# ========== API：批量同步 ==========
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
        reading_date = datetime.strptime(rec['read_date'], '%Y-%m-%d').date()
        point_id = rec.get('point_id')  # 前端已自动计算
        time_label = rec.get('time_label')
        manual_reading = rec.get('manual_reading')
        photo_base64 = rec.get('photo_base64')

        result_item = {'local_id': local_id}

        # 手动输入：直接采信
        if manual_reading is not None:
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
            validated_reading, val_error = validate_reading(reading, room_id, reading_date)
            if val_error:
                result_item['error'] = val_error
                result_item['raw_text'] = raw_text
                results.append(result_item)
                continue

            reading = validated_reading
            source = 'ai'
            confidence = ocr_result.get('confidence', 0)
            error = None

        # 写入 meter_readings 表
        existing = MeterReading.query.filter_by(
            room_id=room_id,
            reading_date=reading_date,
            point_id=point_id
        ).first()

        if existing:
            existing.reading_value = reading
            existing.updated_at = datetime.now()
            existing.updated_by = f'smart_{source}'
            existing.source = source
            existing.photo_path = photo_path
            existing.confidence = confidence
            existing.batch_id = batch_id
            existing.time_label = time_label
            db.session.add(existing)
            record_id = existing.id
        else:
            new_reading = MeterReading(
                room_id=room_id,
                reading_date=reading_date,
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

        result_item.update({
            'id': record_id,
            'reading': reading,
            'source': source,
            'error': error
        })
        results.append(result_item)

        print(f"准备写入: room_id={room_id}, point_id={point_id}, reading={reading}")
    db.session.commit()
    return jsonify({'batch_id': batch_id, 'results': results})

# ========== API：确认提交（复核后更新） ==========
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
            # 更新房间的 last_reading
            room = Room.query.get(record.room_id)
            if room:
                room.last_reading = float(reading)
                room.last_reading_date = record.reading_date
    
    db.session.commit()
    return jsonify({'status': 'ok'})