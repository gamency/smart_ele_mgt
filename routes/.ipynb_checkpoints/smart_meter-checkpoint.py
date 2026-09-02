# routes/smart_meter.py
from flask import Blueprint, request, jsonify, current_app, render_template
from models import db, Room, MeterReading, SystemConfig, SmartSyncLog, Meter
from utils.meter_processor import normalize_reading, normalize_reading_by_type, validate_reading
from utils.ocr_client import scan_meter_image
import uuid, os, base64
from datetime import datetime, timedelta, date
import threading
import time
import sys
from config import CONNECT_TIMEOUT, READ_TIMEOUT, LLM_PROCESS_TIMEOUT
from utils.calc import recalculate_from_date
from sqlalchemy import func, and_   # 添加这一行


bp = Blueprint('smart_meter', __name__, url_prefix='/api/smart')

# ========== 批次状态存储 ==========
batch_status = {}
batch_results = {}
re_recognize_tasks = {}

# ========== 获取当前模型配置 ==========
def get_current_model():
    config = SystemConfig.query.filter_by(config_key='meter_reading_model').first()
    result = config.config_value if config else 'ocr'
    return result

# ========== 页面路由 ==========
@bp.route('/photo')
@bp.route('/photo/<type>')
def photo(type='electric'):
    """智能抄表统一页面"""
    if type not in ['electric', 'cold_water', 'hot_water']:
        type = 'electric'
    rooms = Room.query.filter_by(status='active').order_by(Room.floor, Room.sort_order).all()
    return render_template('smart_photo.html', rooms=rooms, resource_type=type)

@bp.route('/review')
def review():
    return render_template('smart_review.html')

@bp.route('/admin/records')
def admin_records():
    room_id = request.args.get('room_id', type=int)
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    status_filter = request.args.get('status', 'all')
    page = request.args.get('page', 1, type=int)
    per_page = 20

    # 子查询：每个分组的最新记录ID
    subquery = db.session.query(
        SmartSyncLog.room_id,
        SmartSyncLog.read_date,
        SmartSyncLog.point_id,
        SmartSyncLog.resource_type,
        func.max(SmartSyncLog.id).label('max_id')
    ).group_by(
        SmartSyncLog.room_id,
        SmartSyncLog.read_date,
        SmartSyncLog.point_id,
        SmartSyncLog.resource_type
    ).subquery()

    # 主查询：只取每个分组的最新记录
    query = db.session.query(SmartSyncLog).join(
        subquery,
        and_(
            SmartSyncLog.id == subquery.c.max_id,
            SmartSyncLog.room_id == subquery.c.room_id,
            SmartSyncLog.read_date == subquery.c.read_date,
            SmartSyncLog.point_id == subquery.c.point_id,
            SmartSyncLog.resource_type == subquery.c.resource_type
        )
    )

    # 应用筛选条件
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
    elif status_filter == 'pending':
        query = query.filter(SmartSyncLog.status == 'pending')
    elif status_filter == 'processing':
        query = query.filter(SmartSyncLog.status == 'processing')

    pagination = query.order_by(SmartSyncLog.read_date.desc(), SmartSyncLog.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    records = pagination.items

    # 统计信息
    total_count = query.count()
    success_count = query.filter(SmartSyncLog.status == 'success').count()
    error_count = query.filter(SmartSyncLog.status == 'error').count()
    manual_count = query.filter(SmartSyncLog.status == 'manual').count()

    ai_total = query.filter(SmartSyncLog.source == 'ai').count()
    ai_success = query.filter(SmartSyncLog.source == 'ai', SmartSyncLog.status == 'success').count()
    success_rate = round(ai_success / ai_total * 100, 1) if ai_total > 0 else 0

    # Token 统计
    token_stats = db.session.query(
        func.sum(SmartSyncLog.input_tokens).label('total_input'),
        func.sum(SmartSyncLog.output_tokens).label('total_output'),
        func.sum(SmartSyncLog.total_tokens).label('total_tokens'),
        func.count(SmartSyncLog.id).label('count')
    ).filter(
        SmartSyncLog.model_type == 'llm',
        SmartSyncLog.status == 'success'
    )
    if room_id:
        token_stats = token_stats.filter(SmartSyncLog.room_id == room_id)
    if start_date:
        token_stats = token_stats.filter(SmartSyncLog.read_date >= datetime.strptime(start_date, '%Y-%m-%d').date())
    if end_date:
        token_stats = token_stats.filter(SmartSyncLog.read_date <= datetime.strptime(end_date, '%Y-%m-%d').date())

    token_result = token_stats.first()
    total_input_tokens = token_result.total_input or 0 if token_result else 0
    total_output_tokens = token_result.total_output or 0 if token_result else 0
    total_tokens_sum = token_result.total_tokens or 0 if token_result else 0
    llm_count = token_result.count or 0 if token_result else 0

    rooms = Room.query.filter_by(status='active').order_by(Room.floor, Room.sort_order).all()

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
                           success_rate=success_rate,
                           total_input_tokens=total_input_tokens,
                           total_output_tokens=total_output_tokens,
                           total_tokens_sum=total_tokens_sum,
                           llm_count=llm_count)

# ========== API：获取房间列表 ==========
@bp.route('/rooms', methods=['GET'])
def get_rooms():
    rooms = Room.query.filter_by(status='active').order_by(Room.floor, Room.sort_order).all()
    result = []
    for r in rooms:
        # 获取该房间的活跃电表（electric）
        meter = Meter.query.filter_by(room_id=r.id, resource_type='electric', status='active').first()
        last_reading = meter.current_reading if meter else None
        last_reading_date = meter.current_reading_date.strftime('%Y-%m-%d') if meter and meter.current_reading_date else None
        result.append({
            'id': r.id,
            'name': r.name,
            'floor': r.floor,
            'room_type': r.room_type,
            'meter_type': getattr(r, 'meter_type', 'mechanical'),
            'last_reading': last_reading,
            'last_reading_date': last_reading_date,
            'price_per_kwh': r.price_per_kwh
        })
    return jsonify(result)

# ========== 辅助：保存照片 ==========
def save_photo(photo_base64, batch_id, local_id):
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
        return None

# ========== 根据资源类型规整读数 ==========
def normalize_reading_by_type(raw_text, resource_type, meter_type='mechanical'):
    """
    根据资源类型规整读数
    - electric: 沿用原逻辑（含小数点）
    - cold_water / hot_water: 取整数（忽略小数部分）
    """
    if resource_type == 'electric':
        return normalize_reading(raw_text, meter_type)
    else:
        digits = ''.join([c for c in raw_text if c.isdigit()])
        if not digits:
            return None, "未识别到数字"
        # 如果包含小数点，取小数点前的部分（或直接取全部数字）
        # 简单处理：直接返回整数
        return float(digits), None

# 在现有导入之后添加
POINT_24 = 7
POINT_00 = 1
def auto_copy_24_to_00(room_id, read_date, point_id, reading_value, resource_type, source):
    """
    双向同步 24:00 和 次日 00:00 的读数（强一致）
    - 24:00 → 次日 00:00
    - 00:00 → 前一日 24:00
    只对电表执行
    """
    if resource_type != 'electric':
        return None
    
    if point_id == POINT_24:
        target_date = read_date + timedelta(days=1)
        target_point = POINT_00
        log_label = f"24:00→次日00:00"
    elif point_id == POINT_00:
        target_date = read_date - timedelta(days=1)
        target_point = POINT_24
        log_label = f"00:00→前一日24:00"
    else:
        return None
    
    existing = MeterReading.query.filter_by(
        room_id=room_id,
        point_id=target_point,
        reading_date=target_date,
        resource_type=resource_type
    ).first()
    
    if existing:
        existing.reading_value = reading_value
        existing.updated_at = datetime.now()
        existing.updated_by = f'{source}(双向同步)'
        db.session.commit()
        current_app.logger.info(f"✅ 已同步 {log_label}: room={room_id}, value={reading_value}")
        return existing
    else:
        new_reading = MeterReading(
            room_id=room_id,
            point_id=target_point,
            reading_date=target_date,
            reading_value=reading_value,
            resource_type=resource_type,
            source='auto_sync',
            updated_by=f'{source}(双向同步)',
            confirmed=True
        )
        db.session.add(new_reading)
        db.session.commit()
        current_app.logger.info(f"✅ 已新建 {log_label}: room={room_id}, value={reading_value}")
        return new_reading

# ========== 核心保存函数（修复版） ==========
def save_to_meter_readings(room_id, read_date, point_id, reading, source, photo_path, confidence, batch_id, time_label,
                           model_type='ocr', input_tokens=None, output_tokens=None, total_tokens=None, raw_text=None,
                           resource_type='electric'):
    """
    保存读数到 MeterReading，并自动维护 Meter 表
    支持 24:00 → 次日 00:00 自动复制（仅电表）
    """
    print(f"[DEBUG] save_to_meter_readings: room={room_id}, date={read_date}, point={point_id}, value={reading}, resource={resource_type}")

    if point_id == 0:
        print(f"⚠️ 收到 point_id=0，自动修正为 1 (room={room_id})")
        point_id = 1

    # 查找或创建该房间的对应资源类型的 Meter
    meter = Meter.query.filter_by(
        room_id=room_id,
        resource_type=resource_type,
        status='active'
    ).first()
    if not meter:
        meter = Meter(
            room_id=room_id,
            resource_type=resource_type,
            initial_reading=0,
            current_reading=reading,
            current_reading_date=read_date,
            status='active'
        )
        db.session.add(meter)
        db.session.flush()

    # 检查是否已存在该日期的读数
    existing = MeterReading.query.filter_by(
        room_id=room_id,
        reading_date=read_date,
        point_id=point_id,
        resource_type=resource_type
    ).first()

    if existing:
        existing.reading_value = reading
        existing.updated_at = datetime.now()
        existing.updated_by = f'smart_{source}'
        existing.source = source
        if photo_path:
            existing.photo_path = photo_path
        existing.confidence = confidence
        existing.time_label = time_label
        existing.model_type = model_type
        existing.input_tokens = input_tokens
        existing.output_tokens = output_tokens
        existing.total_tokens = total_tokens
        existing.model_raw_text = raw_text
        existing.meter_id = meter.id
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
            time_label=time_label,
            model_type=model_type,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
            model_raw_text=raw_text,
            resource_type=resource_type,
            meter_id=meter.id
        )
        db.session.add(new_reading)
        db.session.flush()
        record_id = new_reading.id

    # ===== 自动复制 24:00 → 次日 00:00（仅电表） =====
    POINT_24 = 7
    POINT_00 = 1
    if point_id == POINT_24 and resource_type == 'electric':
        print(f"[DEBUG] 检测到24:00读数: room={room_id}, date={read_date}, value={reading}")
        next_date = read_date + timedelta(days=1)
        existing_next = MeterReading.query.filter_by(
            room_id=room_id,
            point_id=POINT_00,
            reading_date=next_date,
            resource_type=resource_type
        ).first()

        if not existing_next:
            new_next = MeterReading(
                room_id=room_id,
                point_id=POINT_00,
                reading_date=next_date,
                reading_value=reading,
                updated_by=f'smart_{source}(自动复制)',
                source='auto_copy',
                resource_type=resource_type,
                confirmed=True
            )
            db.session.add(new_next)
            print(f"[DEBUG] ✅ 已复制到次日00:00: room={room_id}, date={next_date}, value={reading}")
        else:
            print(f"[DEBUG] 次日00:00已存在: value={existing_next.reading_value}")
            # 如果已存在且为空或0，则更新
            if existing_next.reading_value is None or existing_next.reading_value == 0:
                existing_next.reading_value = reading
                existing_next.updated_at = datetime.now()
                existing_next.updated_by = f'smart_{source}(自动复制)'
                existing_next.source = 'auto_copy'
                print(f"[DEBUG] ✅ 已更新次日00:00: room={room_id}, date={next_date}, value={reading}")
            else:
                print("[DEBUG] ⏭️ 次日00:00已有非零数据，跳过复制")
    else:
        print(f"[DEBUG] 不触发复制: point_id={point_id}, resource_type={resource_type}")

    # 更新 Meter 当前读数
    meter.current_reading = reading
    meter.current_reading_date = read_date
    meter.updated_at = datetime.now()
    db.session.commit()
    # ===== 新增：自动复制 24:00 -> 次日 00:00 =====
    if point_id == POINT_24:
        auto_copy_24_to_00(room_id, read_date, point_id, reading, resource_type, source)
    print(f"[DEBUG] 保存完成: record_id={record_id}")
    return record_id

# ========== 后台处理函数 ==========
def _process_batch_upload(batch_id, records, upload_folder):
    results = []
    success_count = 0
    failed_count = 0
    
    try:
        current_model = get_current_model()
        for rec in records:
            local_id = rec['local_id']
            room_id = rec['room_id']
            read_date = datetime.strptime(rec['read_date'], '%Y-%m-%d').date()
            point_id = rec['point_id']
            time_label = rec['time_label']
            manual_reading = rec.get('manual_reading')
            photo_path = rec.get('photo_path')
            status = rec.get('status', 'pending_ocr')
            resource_type = rec.get('resource_type')
            if not resource_type:
                # 从 log_entry 获取（因为 log_entry 已保存）
                log_entry = SmartSyncLog.query.filter_by(batch_id=batch_id, local_id=local_id).first()
                if log_entry:
                    resource_type = log_entry.resource_type
                else:
                    resource_type = 'electric'  # 安全回退，但理论上不会发生

            log_entry = SmartSyncLog.query.filter_by(
                batch_id=batch_id,
                local_id=local_id
            ).first()
            if not log_entry:
                continue

            log_entry.status = 'processing'
            db.session.commit()
            
            result_item = {'local_id': local_id}
            
            if status == 'manual_confirmed' and manual_reading is not None:
                reading = float(manual_reading)
                source = 'manual'
                raw_text = None
                input_tokens = output_tokens = total_tokens = None
                confidence = None
                error = None
                model_type = current_model
                model_raw_text = None

                record_id = save_to_meter_readings(
                    room_id, read_date, point_id, reading, source,
                    photo_path, confidence, batch_id, time_label,
                    model_type, input_tokens, output_tokens, total_tokens, model_raw_text,
                    resource_type=resource_type
                )
                log_entry.status = 'manual'
                log_entry.reading_value = reading
                db.session.commit()
                recalculate_from_date(room_id, read_date, resource_type)
                success_count += 1
                result_item.update({'id': record_id, 'reading': reading, 'source': source, 'error': None})
                results.append(result_item)
                continue

            full_path = None
            if photo_path:
                full_path = os.path.join(upload_folder, os.path.basename(photo_path))
            
            if not full_path or not os.path.exists(full_path):
                result_item['error'] = '图片不存在或保存失败'
                failed_count += 1
                log_entry.status = 'error'
                log_entry.error_msg = '图片不存在或保存失败'
                db.session.commit()
                results.append(result_item)
                continue

            room = Room.query.get(room_id)
            if not room:
                result_item['error'] = '房间不存在'
                failed_count += 1
                log_entry.status = 'error'
                log_entry.error_msg = '房间不存在'
                db.session.commit()
                results.append(result_item)
                continue

            if current_model == 'llm':
                try:
                    from utils.llm_client import ark_meter_recognize
                    import concurrent.futures
                    llm_result = None
                    with concurrent.futures.ThreadPoolExecutor() as executor:
                        future = executor.submit(ark_meter_recognize, full_path, resource_type=resource_type)
                        try:
                            llm_result = future.result(timeout=LLM_PROCESS_TIMEOUT)
                        except concurrent.futures.TimeoutError:
                            result_item['error'] = '大模型识别超时'
                            failed_count += 1
                            log_entry.status = 'error'
                            log_entry.error_msg = '大模型识别超时'
                            db.session.commit()
                            results.append(result_item)
                            continue
                    
                    if llm_result and llm_result.get('success'):
                        raw_text = llm_result.get('raw_text', '')
                        print("llm raw text", raw_text)
                        
                        # ===== 水表分支：直接取 LLM 返回的 reading（已包含推理） =====
                        if resource_type in ('cold_water', 'hot_water'):
                            # 优先使用 LLM 解析出的 reading
                            reading = llm_result.get('reading')
                            if reading is None and raw_text:
                                # 极端情况：从 raw_text 提取浮点数作为兜底
                                import re
                                match = re.search(r'(\d+\.?\d*)', raw_text)
                                if match:
                                    reading = float(match.group(1))
                            if reading is None:
                                raise ValueError("水表识别失败，LLM 未返回有效数值")
                            # 直接赋值，完全跳过 normalize_reading_by_type
                            source = 'llm'
                            confidence = None
                            model_raw_text = llm_result.get('full_response', '')
                            input_tokens = llm_result.get('input_tokens')
                            output_tokens = llm_result.get('output_tokens')
                            total_tokens = llm_result.get('total_tokens')
                            error = None
                            model_type = 'llm'
                            norm_error = None  # 无规整错误

                        else:
                            reading, norm_error = normalize_reading_by_type(raw_text, resource_type, room.meter_type)
                            if norm_error:
                                result_item['error'] = norm_error
                                failed_count += 1
                                log_entry.status = 'error'
                                log_entry.error_msg = norm_error
                                db.session.commit()
                                results.append(result_item)
                                continue
                            source = 'llm'
                            confidence = None
                            model_raw_text = llm_result.get('full_response', '')
                            input_tokens = llm_result.get('input_tokens')
                            output_tokens = llm_result.get('output_tokens')
                            total_tokens = llm_result.get('total_tokens')
                            error = None
                            model_type = 'llm'
                    else:
                        error_msg = llm_result.get('error', '大模型识别失败') if llm_result else '大模型返回空结果'
                        result_item['error'] = error_msg
                        failed_count += 1
                        log_entry.status = 'error'
                        log_entry.error_msg = error_msg
                        db.session.commit()
                        results.append(result_item)
                        continue
                except Exception as e:
                    result_item['error'] = f'大模型调用异常: {str(e)}'
                    failed_count += 1
                    log_entry.status = 'error'
                    log_entry.error_msg = f'大模型调用异常: {str(e)}'
                    db.session.commit()
                    results.append(result_item)
                    continue
            else:
                try:
                    ocr_result = scan_meter_image(full_path)
                    if not ocr_result['success']:
                        result_item['error'] = ocr_result['error']
                        failed_count += 1
                        log_entry.status = 'error'
                        log_entry.error_msg = ocr_result['error']
                        db.session.commit()
                        results.append(result_item)
                        continue
                    
                    raw_text = ocr_result['text']
                    reading, norm_error = normalize_reading_by_type(raw_text, resource_type, room.meter_type)
                    if norm_error:
                        result_item['error'] = norm_error
                        failed_count += 1
                        log_entry.status = 'error'
                        log_entry.error_msg = norm_error
                        db.session.commit()
                        results.append(result_item)
                        continue
                    
                    if resource_type == 'electric':
                        validated_reading, val_warning = validate_reading(reading, room_id, read_date)
                        reading = validated_reading if validated_reading else reading
                    else:
                        val_warning = None

                    source = 'ai'
                    confidence = ocr_result.get('confidence', 0.8)
                    input_tokens = output_tokens = total_tokens = None
                    error = val_warning if val_warning else None
                    model_type = 'ocr'
                    model_raw_text = None
                except Exception as e:
                    result_item['error'] = f'OCR调用异常: {str(e)}'
                    failed_count += 1
                    log_entry.status = 'error'
                    log_entry.error_msg = f'OCR调用异常: {str(e)}'
                    db.session.commit()
                    results.append(result_item)
                    continue

            try:
                record_id = save_to_meter_readings(
                    room_id, read_date, point_id, reading, source,
                    photo_path, confidence, batch_id, time_label,
                    model_type, input_tokens, output_tokens, total_tokens, model_raw_text,
                    resource_type=resource_type
                )
                # ===== 双重保险：再次检查是否需要复制 =====
                
                if point_id == POINT_24 and resource_type == 'electric':
                    auto_copy_24_to_00(room_id, read_date, point_id,reading, resource_type, source)
                    
                recalculate_from_date(room_id, read_date)
                
                log_entry.status = 'success'
                log_entry.reading_value = reading
                log_entry.confidence = confidence
                log_entry.raw_text = raw_text[:200] if raw_text else None
                log_entry.model_type = model_type
                log_entry.input_tokens = input_tokens
                log_entry.output_tokens = output_tokens
                log_entry.total_tokens = total_tokens
                log_entry.model_raw_text = model_raw_text
                log_entry.resource_type = resource_type  # 确保设置
                db.session.commit()
                
                success_count += 1
                result_item.update({
                    'id': record_id,
                    'reading': reading,
                    'source': source,
                    'error': None
                })
                results.append(result_item)
                
            except Exception as e:
                result_item['error'] = f'写入数据库失败: {str(e)}'
                failed_count += 1
                log_entry.status = 'error'
                log_entry.error_msg = f'写入数据库失败: {str(e)}'
                db.session.commit()
                results.append(result_item)
                continue
            
            batch_status[batch_id]['completed'] = success_count
            batch_status[batch_id]['failed'] = failed_count
        
        batch_status[batch_id]['status'] = 'completed'
        batch_results[batch_id] = {
            'results': results,
            'summary': {
                'total': len(records),
                'success': success_count,
                'failed': failed_count
            }
        }
        
    except Exception as e:
        batch_status[batch_id]['status'] = 'failed'
        batch_status[batch_id]['error'] = str(e)

# ========== 异步上传接口 ==========
@bp.route('/batch_upload', methods=['POST'])
def batch_upload():
    data = request.get_json()
    records = data.get('records', [])
    if not records:
        return jsonify({'error': '无记录'}), 400

    batch_id = str(uuid.uuid4())
    upload_folder = current_app.config.get('UPLOAD_FOLDER', './uploads')
    os.makedirs(upload_folder, exist_ok=True)

    processed_records = []
    for rec in records:
        local_id = rec.get('local_id')
        room_id = rec.get('room_id')
        read_date = datetime.strptime(rec['read_date'], '%Y-%m-%d').date()
        point_id = rec.get('point_id')
        time_label = rec.get('time_label')
        photo_base64 = rec.get('photo_base64')
        manual_reading = rec.get('manual_reading')
        status = rec.get('status', 'pending_ocr')
        resource_type = rec.get('resource_type')
        if not resource_type:
            return jsonify({'error': f'记录 {local_id} 缺少 resource_type 参数'}), 400

        photo_path = save_photo(photo_base64, batch_id, local_id)

        log_entry = SmartSyncLog(
            batch_id=batch_id,
            local_id=local_id,
            room_id=room_id,
            read_date=read_date,
            point_id=point_id,
            time_label=time_label,
            source='manual' if manual_reading is not None else 'ai',
            status='pending',
            photo_path=photo_path,
            created_at=datetime.now(),
            resource_type=resource_type  # 新增
        )
        db.session.add(log_entry)

        processed_records.append({
            'local_id': local_id,
            'room_id': room_id,
            'read_date': rec['read_date'],
            'point_id': point_id,
            'time_label': time_label,
            'manual_reading': manual_reading,
            'photo_path': photo_path,
            'status': status,
            'resource_type': resource_type,
        })

    db.session.commit()

    batch_status[batch_id] = {
        'status': 'processing',
        'total': len(records),
        'completed': 0,
        'failed': 0,
        'created_at': datetime.now().isoformat()
    }

    app = current_app._get_current_object()
    def run_with_context():
        with app.app_context():
            _process_batch_upload(batch_id, processed_records, upload_folder)
    
    thread = threading.Thread(target=run_with_context, daemon=True)
    thread.start()

    return jsonify({
        'status': 'ok',
        'batch_id': batch_id,
        'uploaded_count': len(records),
        'message': f'已接收 {len(records)} 条记录，后台识别中'
    })

# ========== 查询批次状态 ==========
@bp.route('/batch_status/<batch_id>', methods=['GET'])
def get_batch_status(batch_id):
    status = batch_status.get(batch_id)
    if not status:
        return jsonify({'error': '批次不存在'}), 404

    result = batch_results.get(batch_id)
    response = {
        'batch_id': batch_id,
        'status': status.get('status'),
        'total': status.get('total', 0),
        'completed': status.get('completed', 0),
        'failed': status.get('failed', 0),
        'created_at': status.get('created_at')
    }
    if result:
        response['results'] = result.get('results', [])
        response['summary'] = result.get('summary', {})
    return jsonify(response)

# ========== 获取最近记录 ==========
@bp.route('/recent_records', methods=['GET'])
def get_recent_records():
    limit = request.args.get('limit', 50, type=int)
    records = MeterReading.query.filter(
        MeterReading.source.in_(['ai', 'llm', 'manual'])
    ).order_by(
        MeterReading.created_at.desc()
    ).limit(limit).all()

    result = []
    for r in records:
        room = Room.query.get(r.room_id)
        result.append({
            'id': r.id,
            'room_name': room.name if room else '未知',
            'reading_date': r.reading_date.strftime('%Y-%m-%d'),
            'point_id': r.point_id,
            'reading_value': r.reading_value,
            'source': r.source,
            'model_type': getattr(r, 'model_type', 'ocr'),
            'status': 'success' if r.reading_value is not None else 'pending'
        })
    return jsonify(result)

# ========== API：记录详情 ==========
@bp.route('/record_detail/<int:record_id>')
def record_detail(record_id):
    record = SmartSyncLog.query.get_or_404(record_id)
    
    room = Room.query.get(record.room_id)
    room_name = room.name if room else '未知房间'
    
    point_names = {0:'00:00', 10:'10:00', 12:'12:00', 15:'15:00', 18:'18:00', 21:'21:00', 24:'24:00'}
    
    # 解析历史记录
    history_list = []
    if record.model_raw_text:
        import json
        try:
            parsed = json.loads(record.model_raw_text)
            if isinstance(parsed, list):
                history_list = parsed
            else:
                history_list = [{'old_raw': record.model_raw_text}]
        except:
            history_list = [{'old_raw': record.model_raw_text}]
    
    # 当前记录作为最后一条历史（使用 created_at，如果有 updated_at 则用它）
    timestamp = record.updated_at.isoformat() if hasattr(record, 'updated_at') and record.updated_at else record.created_at.isoformat()
    current_entry = {
        'timestamp': timestamp,
        'reading': record.reading_value,
        'status': record.status,
        'model_type': record.model_type,
        'confidence': record.confidence,
        'source': record.source,
        'tokens': {
            'input': record.input_tokens,
            'output': record.output_tokens,
            'total': record.total_tokens
        } if record.model_type == 'llm' else None,
        'is_current': True
    }
    history_list.append(current_entry)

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
        'photo_path': record.photo_path,
        'photo_url': f"/{record.photo_path}" if record.photo_path else None,
        'status': record.status,
        'error_msg': record.error_msg,
        'model_type': record.model_type,
        'input_tokens': record.input_tokens,
        'output_tokens': record.output_tokens,
        'total_tokens': record.total_tokens,
        'full_response': record.model_raw_text,
        'history': history_list,
        'current_sync_log_id': record.id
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

# ========== 原有批量同步（保留兼容） ==========
@bp.route('/batch_sync', methods=['POST'])
def batch_sync():
    data = request.get_json()
    records = data.get('records', [])
    resource_type = data.get('resource_type', 'electric')
    if not records:
        return jsonify({'error': '无记录'}), 400

    current_model = get_current_model()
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
        rec_resource_type = rec.get('resource_type')
        if not rec_resource_type:
            return jsonify({'error': f'记录 {local_id} 缺少 resource_type 参数'}), 400

        result_item = {'local_id': local_id}

        log_entry = SmartSyncLog(
            batch_id=batch_id,
            local_id=local_id,
            room_id=room_id,
            read_date=read_date,
            point_id=point_id,
            time_label=time_label,
            source='manual' if manual_reading is not None else 'ai',
            model_type=current_model,
            resource_type=rec_resource_type  # 新增
        )

        photo_path = save_photo(photo_base64, batch_id, local_id) if photo_base64 else None
        log_entry.photo_path = photo_path

        if manual_reading is not None:
            reading = float(manual_reading)
            source = 'manual'
            confidence = None
            error = None
            raw_text = None
            input_tokens = output_tokens = total_tokens = None

            save_to_meter_readings(
                room_id, read_date, point_id, reading, source,
                photo_path, confidence, batch_id, time_label,
                model_type=current_model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                total_tokens=total_tokens,
                raw_text=raw_text,
                resource_type=rec_resource_type
            )

            log_entry.status = 'manual'
            log_entry.reading_value = reading
            log_entry.confidence = confidence
            log_entry.model_raw_text = raw_text
            log_entry.input_tokens = input_tokens
            log_entry.output_tokens = output_tokens
            log_entry.total_tokens = total_tokens

            result_item.update({'id': None, 'reading': reading, 'source': source, 'error': None})
        else:
            if not photo_path:
                log_entry.status = 'error'
                log_entry.error_msg = '照片保存失败'
                db.session.add(log_entry)
                db.session.commit()
                result_item['error'] = '照片保存失败'
                results.append(result_item)
                continue

            full_path = os.path.join(upload_folder, os.path.basename(photo_path))
            room = Room.query.get(room_id)
            if not room:
                log_entry.status = 'error'
                log_entry.error_msg = '房间不存在'
                db.session.add(log_entry)
                db.session.commit()
                result_item['error'] = '房间不存在'
                results.append(result_item)
                continue

            if current_model == 'llm':
                try:
                    from utils.llm_client import ark_meter_recognize
                    llm_result = ark_meter_recognize(full_path)
                    if llm_result.get('success'):
                        raw_text = llm_result.get('raw_text', '')
                        reading, norm_error = normalize_reading_by_type(raw_text, rec_resource_type, room.meter_type)
                        if norm_error:
                            log_entry.status = 'error'
                            log_entry.error_msg = norm_error
                            db.session.add(log_entry)
                            db.session.commit()
                            result_item['error'] = norm_error
                            results.append(result_item)
                            continue
                        source = 'llm'
                        confidence = None
                        model_raw_text = llm_result.get('full_response', '')
                        input_tokens = llm_result.get('input_tokens')
                        output_tokens = llm_result.get('output_tokens')
                        total_tokens = llm_result.get('total_tokens')
                        error = None
                        model_type = 'llm'
                    else:
                        log_entry.status = 'error'
                        log_entry.error_msg = llm_result.get('error', '大模型识别失败')
                        db.session.add(log_entry)
                        db.session.commit()
                        result_item['error'] = log_entry.error_msg
                        results.append(result_item)
                        continue
                except Exception as e:
                    log_entry.status = 'error'
                    log_entry.error_msg = str(e)
                    db.session.add(log_entry)
                    db.session.commit()
                    result_item['error'] = str(e)
                    results.append(result_item)
                    continue
            else:
                try:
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
                    reading, norm_error = normalize_reading_by_type(raw_text, rec_resource_type, room.meter_type)
                    if norm_error:
                        log_entry.status = 'error'
                        log_entry.error_msg = norm_error
                        db.session.add(log_entry)
                        db.session.commit()
                        result_item['error'] = norm_error
                        results.append(result_item)
                        continue

                    if rec_resource_type == 'electric':
                        validated_reading, val_warning = validate_reading(reading, room_id, read_date)
                        reading = validated_reading if validated_reading else reading
                    else:
                        val_warning = None

                    source = 'ai'
                    confidence = ocr_result.get('confidence', 0.8)
                    input_tokens = output_tokens = total_tokens = None
                    error = val_warning if val_warning else None
                    model_type = 'ocr'
                    model_raw_text = None
                except Exception as e:
                    log_entry.status = 'error'
                    log_entry.error_msg = str(e)
                    db.session.add(log_entry)
                    db.session.commit()
                    result_item['error'] = str(e)
                    results.append(result_item)
                    continue

            record_id = save_to_meter_readings(
                room_id, read_date, point_id, reading, source,
                photo_path, confidence, batch_id, time_label,
                model_type=model_type,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                total_tokens=total_tokens,
                raw_text=raw_text,
                resource_type=rec_resource_type
            )

            log_entry.status = 'success'
            log_entry.reading_value = reading
            log_entry.confidence = confidence
            log_entry.model_raw_text = raw_text
            log_entry.input_tokens = input_tokens
            log_entry.output_tokens = output_tokens
            log_entry.total_tokens = total_tokens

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

# ========== 重新识别任务 ==========
@bp.route('/re_recognize/<int:sync_log_id>', methods=['POST'])
def re_recognize(sync_log_id):
    log = SmartSyncLog.query.get(sync_log_id)
    if not log:
        return jsonify({'error': '记录不存在'}), 404

    photo_path = log.photo_path
    if not photo_path:
        return jsonify({'error': '找不到照片路径'}), 400

    upload_folder = current_app.config.get('UPLOAD_FOLDER', './uploads')
    full_path = os.path.join(upload_folder, os.path.basename(photo_path))
    if not os.path.exists(full_path):
        return jsonify({'error': f'照片文件不存在: {full_path}'}), 404

    log.status = 'processing'
    db.session.commit()

    task_id = str(uuid.uuid4())
    re_recognize_tasks[task_id] = {
        'status': 'pending',
        'sync_log_id': sync_log_id,
        'created_at': datetime.now().isoformat()
    }

    app = current_app._get_current_object()
    def run_task():
        with app.app_context():
            _execute_re_recognize(task_id, sync_log_id, full_path)

    thread = threading.Thread(target=run_task, daemon=True)
    thread.start()

    return jsonify({
        'status': 'ok',
        'task_id': task_id,
        'message': '识别任务已启动，请稍后查询结果'
    })

# ========== 后台执行重新识别 ==========
# def _execute_re_recognize(task_id, sync_log_id, full_path):
#     try:
#         re_recognize_tasks[task_id]['status'] = 'processing'
#         log = SmartSyncLog.query.get(sync_log_id)
#         if not log:
#             re_recognize_tasks[task_id]['status'] = 'failed'
#             re_recognize_tasks[task_id]['error'] = '记录不存在'
#             return

#         room = Room.query.get(log.room_id)
#         if not room:
#             re_recognize_tasks[task_id]['status'] = 'failed'
#             re_recognize_tasks[task_id]['error'] = '房间不存在'
#             return

#         resource_type = getattr(log, 'resource_type', 'electric')
#         current_model = get_current_model()

#         if current_model == 'llm':
#             from utils.llm_client import ark_meter_recognize
#             result = ark_meter_recognize(full_path)
#             if not result.get('success'):
#                 re_recognize_tasks[task_id]['status'] = 'failed'
#                 re_recognize_tasks[task_id]['error'] = result.get('error', '识别失败')
#                 failed_log = SmartSyncLog(
#                     batch_id=str(uuid.uuid4()),
#                     local_id=f"re_fail_{uuid.uuid4().hex[:8]}",
#                     room_id=log.room_id,
#                     read_date=log.read_date,
#                     point_id=log.point_id,
#                     time_label=log.time_label,
#                     photo_path=log.photo_path,
#                     source='llm',
#                     status='error',
#                     error_msg=result.get('error', '识别失败'),
#                     model_type='llm',
#                     created_at=datetime.now(),
#                     resource_type=resource_type
#                 )
#                 db.session.add(failed_log)
#                 db.session.commit()
#                 return

#             raw_text = result.get('raw_text', '')
#             reading_val, norm_error = normalize_reading_by_type(raw_text, resource_type, room.meter_type)
#             if norm_error:
#                 re_recognize_tasks[task_id]['status'] = 'failed'
#                 re_recognize_tasks[task_id]['error'] = norm_error
#                 return

#             source = 'llm'
#             model_raw_text = result.get('full_response', '')
#             input_tokens = result.get('input_tokens')
#             output_tokens = result.get('output_tokens')
#             total_tokens = result.get('total_tokens')
#             confidence = None
#             model_type = 'llm'

#         else:
#             from utils.ocr_client import scan_meter_image
#             ocr_result = scan_meter_image(full_path)
#             if not ocr_result['success']:
#                 re_recognize_tasks[task_id]['status'] = 'failed'
#                 re_recognize_tasks[task_id]['error'] = ocr_result.get('error', 'OCR识别失败')
#                 failed_log = SmartSyncLog(
#                     batch_id=str(uuid.uuid4()),
#                     local_id=f"re_fail_{uuid.uuid4().hex[:8]}",
#                     room_id=log.room_id,
#                     read_date=log.read_date,
#                     point_id=log.point_id,
#                     time_label=log.time_label,
#                     photo_path=log.photo_path,
#                     source='ai',
#                     status='error',
#                     error_msg=ocr_result.get('error', 'OCR识别失败'),
#                     model_type='ocr',
#                     created_at=datetime.now(),
#                     resource_type=resource_type
#                 )
#                 db.session.add(failed_log)
#                 db.session.commit()
#                 return

#             raw_text = ocr_result['text']
#             reading_val, norm_error = normalize_reading_by_type(raw_text, resource_type, room.meter_type)
#             if norm_error:
#                 re_recognize_tasks[task_id]['status'] = 'failed'
#                 re_recognize_tasks[task_id]['error'] = norm_error
#                 return

#             if resource_type == 'electric':
#                 validated_reading, val_warning = validate_reading(reading_val, log.room_id, log.read_date)
#                 reading_val = validated_reading if validated_reading else reading_val
#             source = 'ai'
#             confidence = ocr_result.get('confidence', 0.8)
#             model_raw_text = None
#             input_tokens = output_tokens = total_tokens = None
#             model_type = 'ocr'

#         photo_rel_path = os.path.basename(full_path)
#         photo_with_dir = f"uploads/{photo_rel_path}"

#         new_log = SmartSyncLog(
#             batch_id=str(uuid.uuid4()),
#             local_id=f"re_{uuid.uuid4().hex[:8]}",
#             room_id=log.room_id,
#             read_date=log.read_date,
#             point_id=log.point_id,
#             time_label=log.time_label,
#             photo_path=photo_with_dir,
#             source=source,
#             status='success',
#             reading_value=reading_val,
#             confidence=confidence,
#             raw_text=raw_text[:200] if raw_text else None,
#             model_type=current_model,
#             input_tokens=input_tokens,
#             output_tokens=output_tokens,
#             total_tokens=total_tokens,
#             model_raw_text=model_raw_text,
#             created_at=datetime.now(),
#             resource_type=resource_type
#         )
#         db.session.add(new_log)
#         db.session.commit()

#         reading = MeterReading.query.filter_by(
#             room_id=log.room_id,
#             reading_date=log.read_date,
#             point_id=log.point_id
#         ).first()

#         if reading:
#             reading.reading_value = reading_val
#             reading.updated_at = datetime.now()
#             reading.updated_by = f'smart_{source}'
#             reading.source = source
#             reading.confidence = confidence
#             reading.model_type = current_model
#             reading.input_tokens = input_tokens
#             reading.output_tokens = output_tokens
#             reading.total_tokens = total_tokens
#             reading.model_raw_text = model_raw_text
#             reading.current_sync_log_id = new_log.id
#             if not reading.photo_path:
#                 reading.photo_path = photo_with_dir
#         else:
#             reading = MeterReading(
#                 room_id=log.room_id,
#                 reading_date=log.read_date,
#                 point_id=log.point_id,
#                 reading_value=reading_val,
#                 updated_by=f'smart_{source}',
#                 source=source,
#                 confidence=confidence,
#                 model_type=current_model,
#                 input_tokens=input_tokens,
#                 output_tokens=output_tokens,
#                 total_tokens=total_tokens,
#                 model_raw_text=model_raw_text,
#                 current_sync_log_id=new_log.id,
#                 photo_path=photo_with_dir,
#                 resource_type=resource_type
#             )
#             db.session.add(reading)

#         db.session.commit()
#         recalculate_from_date(log.room_id, log.read_date)

#         re_recognize_tasks[task_id]['status'] = 'completed'
#         re_recognize_tasks[task_id]['result'] = {
#             'id': reading.id,
#             'reading_value': reading_val,
#             'source': source,
#             'model_type': current_model,
#             'sync_log_id': new_log.id
#         }

#     except Exception as e:
#         import traceback
#         traceback.print_exc()
#         re_recognize_tasks[task_id]['status'] = 'failed'
#         re_recognize_tasks[task_id]['error'] = str(e)

def _execute_re_recognize(task_id, sync_log_id, full_path):
    try:
        re_recognize_tasks[task_id]['status'] = 'processing'
        
        # 获取要更新的记录
        log = SmartSyncLog.query.get(sync_log_id)
        if not log:
            re_recognize_tasks[task_id]['status'] = 'failed'
            re_recognize_tasks[task_id]['error'] = '记录不存在'
            return

        room = Room.query.get(log.room_id)
        if not room:
            re_recognize_tasks[task_id]['status'] = 'failed'
            re_recognize_tasks[task_id]['error'] = '房间不存在'
            return

        resource_type = getattr(log, 'resource_type', 'electric')
        meter_type = getattr(room, 'meter_type', 'mechanical')
        current_model = get_current_model()

        # 执行识别
        if current_model == 'llm':
            from utils.llm_client import ark_meter_recognize
            result = ark_meter_recognize(full_path, resource_type=resource_type)
            if not result.get('success'):
                re_recognize_tasks[task_id]['status'] = 'failed'
                re_recognize_tasks[task_id]['error'] = result.get('error', '识别失败')
                log.status = 'error'
                log.error_msg = result.get('error', '识别失败')
                db.session.commit()
                return

            raw_text = result.get('raw_text', '')
            reading, norm_error = normalize_reading_by_type(raw_text, resource_type, meter_type)
            if norm_error:
                re_recognize_tasks[task_id]['status'] = 'failed'
                re_recognize_tasks[task_id]['error'] = norm_error
                log.status = 'error'
                log.error_msg = norm_error
                db.session.commit()
                return

            source = 'llm'
            model_raw_text = result.get('full_response', '')
            input_tokens = result.get('input_tokens')
            output_tokens = result.get('output_tokens')
            total_tokens = result.get('total_tokens')
            confidence = None
            model_type = 'llm'
        else:
            ocr_result = scan_meter_image(full_path)
            if not ocr_result['success']:
                re_recognize_tasks[task_id]['status'] = 'failed'
                re_recognize_tasks[task_id]['error'] = ocr_result.get('error', 'OCR识别失败')
                log.status = 'error'
                log.error_msg = ocr_result.get('error', 'OCR识别失败')
                db.session.commit()
                return

            raw_text = ocr_result['text']
            reading, norm_error = normalize_reading_by_type(raw_text, resource_type, meter_type)
            if norm_error:
                re_recognize_tasks[task_id]['status'] = 'failed'
                re_recognize_tasks[task_id]['error'] = norm_error
                log.status = 'error'
                log.error_msg = norm_error
                db.session.commit()
                return

            # 只对电表做校验
            if resource_type == 'electric':
                validated_reading, val_warning = validate_reading(reading, log.room_id, log.read_date)
                reading = validated_reading if validated_reading else reading
            else:
                val_warning = None

            source = 'ai'
            confidence = ocr_result.get('confidence', 0.8)
            input_tokens = output_tokens = total_tokens = None
            model_type = 'ocr'
            model_raw_text = None

        # ===== 关键：累积历史记录到 model_raw_text =====
        # 如果原来有内容，追加历史
        history_entry = {
            'timestamp': datetime.now().isoformat(),
            'reading': log.reading_value,
            'status': log.status,
            'model_type': log.model_type,
            'confidence': log.confidence,
            'source': log.source,
            'tokens': {
                'input': log.input_tokens,
                'output': log.output_tokens,
                'total': log.total_tokens
            } if log.model_type == 'llm' else None
        }
        
        old_history = log.model_raw_text or ''
        if old_history:
            # 尝试解析为JSON列表，如果失败则当作纯文本
            try:
                import json
                history_list = json.loads(old_history) if old_history.startswith('[') else [{'old_raw': old_history}]
                if not isinstance(history_list, list):
                    history_list = [{'old_raw': old_history}]
                history_list.append(history_entry)
                new_history = json.dumps(history_list, ensure_ascii=False)
            except:
                # 如果解析失败，简单追加
                new_history = old_history + '\n---\n' + str(history_entry)
        else:
            import json
            new_history = json.dumps([history_entry], ensure_ascii=False)

        # ===== 更新当前记录 =====
        log.status = 'success'
        log.reading_value = reading
        log.confidence = confidence
        log.raw_text = raw_text[:200] if raw_text else None
        log.model_type = model_type
        log.input_tokens = input_tokens
        log.output_tokens = output_tokens
        log.total_tokens = total_tokens
        # log.model_raw_text = new_history  # 累积历史
        if model_type == 'llm':
            log.model_raw_text = model_raw_text
        else:
            log.model_raw_text = new_history
        log.error_msg = None
        log.updated_at = datetime.now()
        db.session.commit()

        # 更新 MeterReading
        existing_reading = MeterReading.query.filter_by(
            room_id=log.room_id,
            reading_date=log.read_date,
            point_id=log.point_id,
            resource_type=resource_type
        ).first()

        if existing_reading:
            existing_reading.reading_value = reading
            existing_reading.updated_at = datetime.now()
            existing_reading.updated_by = f'smart_{source}'
            existing_reading.source = source
            existing_reading.confidence = confidence
            existing_reading.model_type = model_type
            existing_reading.input_tokens = input_tokens
            existing_reading.output_tokens = output_tokens
            existing_reading.total_tokens = total_tokens
            existing_reading.model_raw_text = new_history
            existing_reading.current_sync_log_id = log.id
        else:
            # 如果没有，创建新的
            new_reading = MeterReading(
                room_id=log.room_id,
                reading_date=log.read_date,
                point_id=log.point_id,
                reading_value=reading,
                updated_by=f'smart_{source}',
                source=source,
                confidence=confidence,
                model_type=model_type,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                total_tokens=total_tokens,
                model_raw_text=new_history,
                current_sync_log_id=log.id,
                photo_path=log.photo_path,
                resource_type=resource_type
            )
            db.session.add(new_reading)
        db.session.commit()

        # 只有电表才触发日统计重算
        if resource_type == 'electric':
            recalculate_from_date(log.room_id, log.read_date, resource_type)

        re_recognize_tasks[task_id]['status'] = 'completed'
        re_recognize_tasks[task_id]['result'] = {
            'id': log.id,
            'reading_value': reading,
            'source': source,
            'model_type': model_type,
            'sync_log_id': log.id
        }

    except Exception as e:
        import traceback
        traceback.print_exc()
        re_recognize_tasks[task_id]['status'] = 'failed'
        re_recognize_tasks[task_id]['error'] = str(e)
        # 如果出错，把当前记录标记为错误
        try:
            log = SmartSyncLog.query.get(sync_log_id)
            if log:
                log.status = 'error'
                log.error_msg = str(e)
                db.session.commit()
        except:
            pass

# ========== 查询重新识别任务状态 ==========
@bp.route('/re_recognize_status/<task_id>', methods=['GET'])
def re_recognize_status(task_id):
    task = re_recognize_tasks.get(task_id)
    if not task:
        return jsonify({'error': '任务不存在'}), 404

    return jsonify({
        'status': task['status'],
        'error': task.get('error'),
        'result': task.get('result'),
        'created_at': task.get('created_at')
    })