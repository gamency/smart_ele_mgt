from flask import Blueprint, request, jsonify, current_app, render_template
from models import db, Room, MeterReading, SystemConfig, SmartSyncLog, Meter
from utils.meter_processor import normalize_reading, validate_reading
from utils.ocr_client import scan_meter_image
import uuid, os, base64
from datetime import datetime
import threading
import time
import sys
from config import CONNECT_TIMEOUT, READ_TIMEOUT, LLM_PROCESS_TIMEOUT
from utils.calc import recalculate_from_date


bp = Blueprint('smart_meter', __name__, url_prefix='/api/smart')


# ========== 批次状态存储 ==========
batch_status = {}
batch_results = {}


# ========== 获取当前模型配置 ==========
def get_current_model():
    config = SystemConfig.query.filter_by(config_key='meter_reading_model').first()
    result = config.config_value if config else 'ocr'
    print(f"[DEBUG] get_current_model() 返回: {result}")
    return result


# ========== 页面路由 ==========
@bp.route('/photo')
def photo():
    return render_template('smart_photo.html')


@bp.route('/review')
def review():
    return render_template('smart_review.html')


# ========== 后台管理：智能抄表记录 ==========
@bp.route('/admin/records')
def admin_records():
    room_id = request.args.get('room_id', type=int)
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    status_filter = request.args.get('status', 'all')
    page = request.args.get('page', 1, type=int)
    per_page = 20

    # 子查询：每个 (room_id, read_date, point_id) 组合的最新记录
    from sqlalchemy import func, and_

    subquery = db.session.query(
        SmartSyncLog.room_id,
        SmartSyncLog.read_date,
        SmartSyncLog.point_id,
        func.max(SmartSyncLog.created_at).label('max_created_at')
    ).group_by(
        SmartSyncLog.room_id,
        SmartSyncLog.read_date,
        SmartSyncLog.point_id
    ).subquery()

    # 主查询：只取每个组合的最新记录
    query = db.session.query(SmartSyncLog).join(
        subquery,
        and_(
            SmartSyncLog.room_id == subquery.c.room_id,
            SmartSyncLog.read_date == subquery.c.read_date,
            SmartSyncLog.point_id == subquery.c.point_id,
            SmartSyncLog.created_at == subquery.c.max_created_at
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

    rooms = Room.query.filter_by(status='active').order_by(Room.floor, Room.sort_order).all()

    # 统计信息（基于最新记录）
    total_count = query.count()
    success_count = query.filter(SmartSyncLog.status == 'success').count()
    error_count = query.filter(SmartSyncLog.status == 'error').count()
    manual_count = query.filter(SmartSyncLog.status == 'manual').count()

    ai_total = query.filter(SmartSyncLog.source == 'ai').count()
    ai_success = query.filter(SmartSyncLog.source == 'ai', SmartSyncLog.status == 'success').count()
    success_rate = round(ai_success / ai_total * 100, 1) if ai_total > 0 else 0

    # ===== 2. Token 消耗统计（只统计大模型，且 status=success） =====
    token_query = query.filter(
        SmartSyncLog.model_type == 'llm',
        SmartSyncLog.status == 'success'
    )

    token_stats = db.session.query(
        func.sum(SmartSyncLog.input_tokens).label('total_input'),
        func.sum(SmartSyncLog.output_tokens).label('total_output'),
        func.sum(SmartSyncLog.total_tokens).label('total_tokens'),
        func.count(SmartSyncLog.id).label('count')
    ).filter(
        SmartSyncLog.model_type == 'llm',
        SmartSyncLog.status == 'success'
    )

    # 应用相同的筛选条件（房间、日期）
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
                           # ===== 新增 Token 统计 =====
                           total_input_tokens=total_input_tokens,
                           total_output_tokens=total_output_tokens,
                           total_tokens_sum=total_tokens_sum,
                           llm_count=llm_count)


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
    if not photo_base64:
        print(f"[DEBUG] save_photo: photo_base64 为空")
        return None
    try:
        print(f"[DEBUG] save_photo: 开始保存, batch_id={batch_id}, local_id={local_id}")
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
        
        print(f"[DEBUG] save_photo: 保存成功, {filepath}")
        return f"uploads/{filename}"
    except Exception as e:
        print(f"[DEBUG] save_photo: 失败, {str(e)}")
        return None


# def save_to_meter_readings(room_id, read_date, point_id, reading, source, photo_path, confidence, batch_id, time_label,
#                            model_type='ocr', input_tokens=None, output_tokens=None, total_tokens=None, raw_text=None):
#     existing = MeterReading.query.filter_by(
#         room_id=room_id,
#         reading_date=read_date,
#         point_id=point_id
#     ).first()

#     if existing:
#         existing.reading_value = reading
#         existing.updated_at = datetime.now()
#         existing.updated_by = f'smart_{source}'
#         existing.source = source
#         if photo_path:
#             existing.photo_path = photo_path
#         existing.confidence = confidence
#         existing.batch_id = batch_id
#         existing.time_label = time_label
#         existing.model_type = model_type
#         existing.input_tokens = input_tokens
#         existing.output_tokens = output_tokens
#         existing.total_tokens = total_tokens
#         existing.model_raw_text = raw_text
#         db.session.add(existing)
#         record_id = existing.id
#     else:
#         new_reading = MeterReading(
#             room_id=room_id,
#             reading_date=read_date,
#             point_id=point_id,
#             reading_value=reading,
#             updated_by=f'smart_{source}',
#             source=source,
#             photo_path=photo_path,
#             confidence=confidence,
#             batch_id=batch_id,
#             time_label=time_label,
#             model_type=model_type,
#             input_tokens=input_tokens,
#             output_tokens=output_tokens,
#             total_tokens=total_tokens,
#             model_raw_text=raw_text
#         )
#         db.session.add(new_reading)
#         db.session.flush()
#         record_id = new_reading.id

#     db.session.commit()
#     return record_id

def save_to_meter_readings(room_id, read_date, point_id, reading, source, photo_path, confidence, batch_id, time_label,
                           model_type='ocr', input_tokens=None, output_tokens=None, total_tokens=None, raw_text=None,
                           resource_type='electric'):
    # 获取或创建该房间的资源类型对应的 Meter
    meter = Meter.query.filter_by(room_id=room_id, resource_type=resource_type, status='active').first()
    if not meter:
        # 如果没有 active 的 Meter，则创建一个默认的（用于关联读数，但可能不准确，建议预先创建）
        # 获取该房间已有的该类型 Meter，即使 inactive 也可以，但最好新建
        meter = Meter(
            room_id=room_id,
            resource_type=resource_type,
            initial_reading=0,
            current_reading=reading,
            current_reading_date=read_date,
            status='active'
        )
        db.session.add(meter)
        db.session.flush()  # 获取 id

    # 检查是否已存在该日期、该点位的读数（电表保留 point_id，水表 point_id 可为 0）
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
        existing.batch_id = batch_id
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
            batch_id=batch_id,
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

    # 更新 Meter 当前读数
    meter.current_reading = reading
    meter.current_reading_date = read_date
    meter.updated_at = datetime.now()
    db.session.commit()
    return record_id


# ========== 后台处理函数 ==========
def _process_batch_upload(batch_id, records, upload_folder):
    """
    后台处理批次识别（图片已在 batch_upload 中保存）
    records 包含字段：local_id, room_id, read_date, point_id, time_label, photo_path, manual_reading, status
    """
    print(f"[DEBUG] ===== 批次 {batch_id} 开始处理 =====")
    print(f"[DEBUG] 记录数: {len(records)}")
    sys.stdout.flush()
    
    results = []
    success_count = 0
    failed_count = 0
    
    try:
        current_model = get_current_model()
        print(f"[DEBUG] 当前模型配置: {current_model}")
        sys.stdout.flush()
        
        for idx, rec in enumerate(records):
            print(f"[DEBUG] === 处理第 {idx+1}/{len(records)} 条记录 ===")
            sys.stdout.flush()
            
            local_id = rec['local_id']
            room_id = rec['room_id']
            read_date = datetime.strptime(rec['read_date'], '%Y-%m-%d').date()
            point_id = rec['point_id']
            time_label = rec['time_label']
            manual_reading = rec.get('manual_reading')
            photo_path = rec.get('photo_path')
            status = rec.get('status', 'pending_ocr')

            # 获取 log_entry
            log_entry = SmartSyncLog.query.filter_by(
                batch_id=batch_id,
                local_id=local_id
            ).first()
            if not log_entry:
                print(f"[DEBUG] 找不到 log_entry，跳过")
                continue

            # 更新状态为 processing
            log_entry.status = 'processing'
            db.session.commit()
            print(f"[DEBUG] 已更新状态为 processing")
            sys.stdout.flush()
            
            result_item = {'local_id': local_id}
            
            # 手动输入处理
            if status == 'manual_confirmed' and manual_reading is not None:
                print(f"[DEBUG] 手动输入模式")
                sys.stdout.flush()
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
                    model_type, input_tokens, output_tokens, total_tokens, model_raw_text, resource_type='electric'
                )
                log_entry.status = 'manual'
                log_entry.reading_value = reading
                db.session.commit()
                
                # 重新计算 DailyStat
                recalculate_from_date(room_id, read_date)
                
                success_count += 1
                result_item.update({
                    'id': record_id,
                    'reading': reading,
                    'source': source,
                    'error': None
                })
                results.append(result_item)
                continue

            # ===== 识别流程 =====
            # 检查图片是否存在
            full_path = None
            if photo_path:
                full_path = os.path.join(upload_folder, os.path.basename(photo_path))
            
            if not full_path or not os.path.exists(full_path):
                print(f"[DEBUG] 图片不存在: {full_path}")
                sys.stdout.flush()
                result_item['error'] = '图片不存在或保存失败'
                failed_count += 1
                log_entry.status = 'error'
                log_entry.error_msg = '图片不存在或保存失败'
                db.session.commit()
                results.append(result_item)
                continue
            
            print(f"[DEBUG] 开始识别，当前模型: {current_model}")
            sys.stdout.flush()
            
            try:
                if current_model == 'llm':
                    print(f"[DEBUG] ===== 进入大模型分支 =====")
                    sys.stdout.flush()
                    try:
                        from utils.llm_client import ark_meter_recognize
                        print(f"[DEBUG] 调用大模型识别...")
                        sys.stdout.flush()
                        
                        import concurrent.futures
                        llm_result = None
                        with concurrent.futures.ThreadPoolExecutor() as executor:
                            future = executor.submit(ark_meter_recognize, full_path)
                            try:
                                llm_result = future.result(timeout=LLM_PROCESS_TIMEOUT)
                                print(f"[DEBUG] 大模型返回结果: {llm_result}")
                                sys.stdout.flush()
                            except concurrent.futures.TimeoutError:
                                print(f"[DEBUG] 大模型识别超时 ({LLM_PROCESS_TIMEOUT}s)")
                                sys.stdout.flush()
                                result_item['error'] = '大模型识别超时'
                                failed_count += 1
                                log_entry.status = 'error'
                                log_entry.error_msg = '大模型识别超时'
                                db.session.commit()
                                results.append(result_item)
                                continue
                        
                        if llm_result and llm_result.get('success'):
                            reading = float(llm_result['reading'])
                            source = 'llm'
                            confidence = None
                            raw_text = llm_result.get('raw_text', '')
                            model_raw_text = llm_result.get('full_response', '')
                            input_tokens = llm_result.get('input_tokens')
                            output_tokens = llm_result.get('output_tokens')
                            total_tokens = llm_result.get('total_tokens')
                            error = None
                            model_type = 'llm'
                            print(f"[DEBUG] 大模型识别成功，读数: {reading}, 完整输出长度: {len(model_raw_text)}")
                            sys.stdout.flush()
                        else:
                            error_msg = llm_result.get('error', '大模型识别失败') if llm_result else '大模型返回空结果'
                            print(f"[DEBUG] 大模型识别失败: {error_msg}")
                            sys.stdout.flush()
                            result_item['error'] = error_msg
                            failed_count += 1
                            log_entry.status = 'error'
                            log_entry.error_msg = error_msg
                            db.session.commit()
                            results.append(result_item)
                            continue
                    except ImportError as e:
                        print(f"[DEBUG] 导入 llm_client 失败: {e}")
                        sys.stdout.flush()
                        result_item['error'] = f'导入大模型客户端失败: {e}'
                        failed_count += 1
                        log_entry.status = 'error'
                        log_entry.error_msg = f'导入大模型客户端失败: {e}'
                        db.session.commit()
                        results.append(result_item)
                        continue
                    except Exception as e:
                        print(f"[DEBUG] 大模型调用异常: {e}")
                        sys.stdout.flush()
                        import traceback
                        traceback.print_exc()
                        result_item['error'] = f'大模型调用异常: {str(e)}'
                        failed_count += 1
                        log_entry.status = 'error'
                        log_entry.error_msg = f'大模型调用异常: {str(e)}'
                        db.session.commit()
                        results.append(result_item)
                        continue
                else:
                    print(f"[DEBUG] ===== 进入 OCR 分支 =====")
                    sys.stdout.flush()
                    try:
                        from utils.ocr_client import scan_meter_image
                        print(f"[DEBUG] 调用 OCR 识别...")
                        sys.stdout.flush()
                        ocr_result = scan_meter_image(full_path)
                        print(f"[DEBUG] OCR 返回结果: {ocr_result}")
                        sys.stdout.flush()
                        if not ocr_result['success']:
                            result_item['error'] = ocr_result['error']
                            failed_count += 1
                            log_entry.status = 'error'
                            log_entry.error_msg = ocr_result['error']
                            db.session.commit()
                            results.append(result_item)
                            continue
                        
                        raw_text = ocr_result['text']
                        room = Room.query.get(room_id)
                        if not room:
                            result_item['error'] = '房间不存在'
                            failed_count += 1
                            log_entry.status = 'error'
                            log_entry.error_msg = '房间不存在'
                            db.session.commit()
                            results.append(result_item)
                            continue
                        
                        from utils.meter_processor import normalize_reading, validate_reading
                        reading, norm_error = normalize_reading(raw_text, room.meter_type)
                        if norm_error:
                            result_item['error'] = norm_error
                            failed_count += 1
                            log_entry.status = 'error'
                            log_entry.error_msg = norm_error
                            db.session.commit()
                            results.append(result_item)
                            continue
                        
                        validated_reading, val_warning = validate_reading(reading, room_id, read_date)
                        reading = validated_reading if validated_reading else reading
                        source = 'ai'
                        confidence = ocr_result.get('confidence', 0.8)
                        input_tokens = output_tokens = total_tokens = None
                        error = val_warning if val_warning else None
                        model_type = 'ocr'
                        model_raw_text = None
                        print(f"[DEBUG] OCR 识别成功，读数: {reading}")
                        sys.stdout.flush()
                    except ImportError as e:
                        print(f"[DEBUG] 导入 ocr_client 失败: {e}")
                        sys.stdout.flush()
                        result_item['error'] = f'导入OCR客户端失败: {e}'
                        failed_count += 1
                        log_entry.status = 'error'
                        log_entry.error_msg = f'导入OCR客户端失败: {e}'
                        db.session.commit()
                        results.append(result_item)
                        continue
                    except Exception as e:
                        print(f"[DEBUG] OCR 调用异常: {e}")
                        sys.stdout.flush()
                        import traceback
                        traceback.print_exc()
                        result_item['error'] = f'OCR调用异常: {str(e)}'
                        failed_count += 1
                        log_entry.status = 'error'
                        log_entry.error_msg = f'OCR调用异常: {str(e)}'
                        db.session.commit()
                        results.append(result_item)
                        continue
                            
            except Exception as e:
                print(f"[DEBUG] 识别异常: {str(e)}")
                sys.stdout.flush()
                import traceback
                traceback.print_exc()
                result_item['error'] = f'识别异常: {str(e)}'
                failed_count += 1
                log_entry.status = 'error'
                log_entry.error_msg = f'识别异常: {str(e)}'
                db.session.commit()
                results.append(result_item)
                continue
            
            # 写入数据库
            try:
                record_id = save_to_meter_readings(
                    room_id, read_date, point_id, reading, source,
                    photo_path, confidence, batch_id, time_label,
                    model_type, input_tokens, output_tokens, total_tokens, model_raw_text, resource_type='electric'
                )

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
                db.session.commit()
                
                success_count += 1
                result_item.update({
                    'id': record_id,
                    'reading': reading,
                    'source': source,
                    'error': None
                })
                results.append(result_item)
                print(f"[DEBUG] 记录保存成功，ID: {record_id}")
                sys.stdout.flush()
                
            except Exception as e:
                print(f"[DEBUG] 写入数据库失败: {str(e)}")
                sys.stdout.flush()
                result_item['error'] = f'写入数据库失败: {str(e)}'
                failed_count += 1
                log_entry.status = 'error'
                log_entry.error_msg = f'写入数据库失败: {str(e)}'
                db.session.commit()
                results.append(result_item)
                continue
            
            # 更新进度
            batch_status[batch_id]['completed'] = success_count
            batch_status[batch_id]['failed'] = failed_count
            print(f"[DEBUG] 当前进度: 成功 {success_count}, 失败 {failed_count}")
            sys.stdout.flush()
        
        print(f"[DEBUG] ===== 批次 {batch_id} 处理完成 =====")
        print(f"[DEBUG] 最终结果: 成功 {success_count}, 失败 {failed_count}")
        sys.stdout.flush()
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
        print(f"[DEBUG] ===== 批次 {batch_id} 异常 =====")
        print(f"[DEBUG] 异常: {str(e)}")
        sys.stdout.flush()
        import traceback
        traceback.print_exc()
        batch_status[batch_id]['status'] = 'failed'
        batch_status[batch_id]['error'] = str(e)


# ========== 异步上传接口 ==========
@bp.route('/batch_upload', methods=['POST'])
def batch_upload():
    """快速接收图片数据，立即返回，后台异步识别"""
    print(f"[DEBUG] ===== batch_upload 被调用 =====")
    sys.stdout.flush()
    
    data = request.get_json()
    records = data.get('records', [])
    print(f"[DEBUG] 接收到 {len(records)} 条记录")
    sys.stdout.flush()
    
    if not records:
        return jsonify({'error': '无记录'}), 400

    batch_id = str(uuid.uuid4())
    uploaded_count = len(records)
    print(f"[DEBUG] 生成批次ID: {batch_id}")
    sys.stdout.flush()

    upload_folder = current_app.config.get('UPLOAD_FOLDER', './uploads')
    os.makedirs(upload_folder, exist_ok=True)

    # ===== 第一步：立即保存所有图片 =====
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

        # 保存图片
        photo_path = None
        if photo_base64:
            photo_path = save_photo(photo_base64, batch_id, local_id)
            if photo_path:
                print(f"[DEBUG] 图片保存成功: {photo_path}")
            else:
                print(f"[DEBUG] 图片保存失败")
        else:
            print(f"[DEBUG] photo_base64 为空")

        # 创建 pending 记录（含 photo_path）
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
            created_at=datetime.now()
        )
        db.session.add(log_entry)

        # 构建要传给后台线程的记录（不需要 photo_base64 了）
        processed_records.append({
            'local_id': local_id,
            'room_id': room_id,
            'read_date': rec['read_date'],
            'point_id': point_id,
            'time_label': time_label,
            'manual_reading': manual_reading,
            'photo_path': photo_path,
            'status': status,
        })

    db.session.commit()
    print(f"[DEBUG] 已创建 {len(records)} 条 pending 记录")
    sys.stdout.flush()

    # 记录批次状态
    batch_status[batch_id] = {
        'status': 'processing',
        'total': uploaded_count,
        'completed': 0,
        'failed': 0,
        'created_at': datetime.now().isoformat()
    }

    # ===== 第二步：启动后台线程（只负责识别） =====
    app = current_app._get_current_object()
    print(f"[DEBUG] 启动后台线程...")
    sys.stdout.flush()
    
    def run_with_context():
        with app.app_context():
            _process_batch_upload(batch_id, processed_records, upload_folder)
    
    thread = threading.Thread(target=run_with_context, daemon=True)
    thread.start()
    print(f"[DEBUG] 后台线程已启动")
    sys.stdout.flush()

    return jsonify({
        'status': 'ok',
        'batch_id': batch_id,
        'uploaded_count': uploaded_count,
        'message': f'已接收 {uploaded_count} 条记录，图片已保存，后台识别中'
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
    # 查询该房间、日期、时间点的所有历史记录（通过 sync_logs）
    history = SmartSyncLog.query.filter(
        SmartSyncLog.room_id == record.room_id,
        SmartSyncLog.read_date == record.read_date,
        SmartSyncLog.point_id == record.point_id
    ).order_by(SmartSyncLog.created_at.desc()).all()

    history_list = []
    for h in history:
        history_list.append({
            'id': h.id,
            'reading_value': h.reading_value,
            'status': h.status,
            'error_msg': h.error_msg,
            'source': h.source,
            'model_type': h.model_type,
            'total_tokens': h.total_tokens,
            'created_at': h.created_at.isoformat() if h.created_at else None,
            'is_current': h.id == record.current_sync_log_id if hasattr(record, 'current_sync_log_id') else False,
            'model_raw_text': h.model_raw_text,
        })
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
        'current_sync_log_id': record.current_sync_log_id if hasattr(record, 'current_sync_log_id') else None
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

        result_item = {'local_id': local_id}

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

        photo_path = save_photo(photo_base64, batch_id, local_id) if photo_base64 else None
        log_entry.photo_path = photo_path

        if manual_reading is not None:
            reading = float(manual_reading)
            source = 'manual'
            confidence = None
            error = None
            raw_text = None
            input_tokens = output_tokens = total_tokens = None

            save_to_meter_readings(room_id, read_date, point_id, reading, source,
                                   photo_path, confidence, batch_id, time_label,
                                   model_type=current_model,
                                   input_tokens=input_tokens,
                                   output_tokens=output_tokens,
                                   total_tokens=total_tokens,
                                   raw_text=raw_text,
                                   resource_type='electric')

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

            if current_model == 'llm':
                try:
                    from utils.llm_client import ark_meter_recognize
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

                reading, norm_error = normalize_reading(raw_text, room.meter_type)
                if norm_error:
                    log_entry.status = 'error'
                    log_entry.error_msg = norm_error
                    db.session.add(log_entry)
                    db.session.commit()
                    result_item['error'] = norm_error
                    results.append(result_item)
                    continue

                validated_reading, val_warning = validate_reading(reading, room_id, read_date)
                reading = validated_reading if validated_reading else reading
                source = 'ai'
                confidence = ocr_result.get('confidence', 0.8)
                error = val_warning if val_warning else None
                input_tokens = output_tokens = total_tokens = None

            record_id = save_to_meter_readings(
                room_id, read_date, point_id, reading, source,
                photo_path, confidence, batch_id, time_label,
                model_type=current_model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                total_tokens=total_tokens,
                raw_text=raw_text,
                resource_type='electric'
            )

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


# ========== 重新识别任务存储 ==========
re_recognize_tasks = {}


# ========== 重新识别 - 异步提交 ==========
@bp.route('/re_recognize/<int:sync_log_id>', methods=['POST'])
def re_recognize(sync_log_id):
    """
    重新识别 - 异步处理
    立即返回任务ID，后台执行识别
    """
    log = SmartSyncLog.query.get(sync_log_id)
    if not log:
        return jsonify({'error': '记录不存在'}), 404

    # 检查是否有照片路径
    photo_path = log.photo_path
    if not photo_path:
        return jsonify({'error': '找不到照片路径'}), 400

    upload_folder = current_app.config.get('UPLOAD_FOLDER', './uploads')
    full_path = os.path.join(upload_folder, os.path.basename(photo_path))
    if not os.path.exists(full_path):
        return jsonify({'error': f'照片文件不存在: {full_path}'}), 404

    # ===== 立即更新状态为 processing（持久化） =====
    log.status = 'processing'
    db.session.commit()
    print(f"[DEBUG] 记录 {sync_log_id} 状态已更新为 processing")
    sys.stdout.flush()

    # 生成任务ID
    task_id = str(uuid.uuid4())
    re_recognize_tasks[task_id] = {
        'status': 'pending',
        'sync_log_id': sync_log_id,
        'created_at': datetime.now().isoformat()
    }

    # 启动后台线程执行识别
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
def _execute_re_recognize(task_id, sync_log_id, full_path):
    """执行重新识别的后台任务"""
    try:
        # 更新任务状态为处理中
        re_recognize_tasks[task_id]['status'] = 'processing'

        # 获取原始 sync_log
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

        current_model = get_current_model()

        # 执行识别
        if current_model == 'llm':
            from utils.llm_client import ark_meter_recognize
            result = ark_meter_recognize(full_path)
            if not result.get('success'):
                re_recognize_tasks[task_id]['status'] = 'failed'
                re_recognize_tasks[task_id]['error'] = result.get('error', '识别失败')
                # 记录失败日志
                failed_log = SmartSyncLog(
                    batch_id=str(uuid.uuid4()),
                    local_id=f"re_fail_{uuid.uuid4().hex[:8]}",
                    room_id=log.room_id,
                    read_date=log.read_date,
                    point_id=log.point_id,
                    time_label=log.time_label,
                    photo_path=log.photo_path,
                    source='llm',
                    status='error',
                    error_msg=result.get('error', '识别失败'),
                    model_type='llm',
                    created_at=datetime.now()
                )
                db.session.add(failed_log)
                db.session.commit()
                return

            reading_val = float(result['reading'])
            source = 'llm'
            raw_text = result.get('raw_text', '')
            model_raw_text = result.get('full_response', '')
            input_tokens = result.get('input_tokens')
            output_tokens = result.get('output_tokens')
            total_tokens = result.get('total_tokens')
            confidence = None

        else:
            from utils.ocr_client import scan_meter_image
            ocr_result = scan_meter_image(full_path)
            if not ocr_result['success']:
                re_recognize_tasks[task_id]['status'] = 'failed'
                re_recognize_tasks[task_id]['error'] = ocr_result.get('error', 'OCR识别失败')
                # 记录失败日志
                failed_log = SmartSyncLog(
                    batch_id=str(uuid.uuid4()),
                    local_id=f"re_fail_{uuid.uuid4().hex[:8]}",
                    room_id=log.room_id,
                    read_date=log.read_date,
                    point_id=log.point_id,
                    time_label=log.time_label,
                    photo_path=log.photo_path,
                    source='ai',
                    status='error',
                    error_msg=ocr_result.get('error', 'OCR识别失败'),
                    model_type='ocr',
                    created_at=datetime.now()
                )
                db.session.add(failed_log)
                db.session.commit()
                return

            raw_text = ocr_result['text']
            from utils.meter_processor import normalize_reading, validate_reading
            reading_val, norm_error = normalize_reading(raw_text, room.meter_type)
            if norm_error:
                re_recognize_tasks[task_id]['status'] = 'failed'
                re_recognize_tasks[task_id]['error'] = norm_error
                return
            validated_reading, val_warning = validate_reading(reading_val, log.room_id, log.read_date)
            reading_val = validated_reading if validated_reading else reading_val
            source = 'ai'
            confidence = ocr_result.get('confidence', 0.8)
            model_raw_text = None
            input_tokens = output_tokens = total_tokens = None

        # 创建新的 sync_log（成功记录）
        photo_rel_path = os.path.basename(full_path)
        photo_with_dir = f"uploads/{photo_rel_path}"

        new_log = SmartSyncLog(
            batch_id=str(uuid.uuid4()),
            local_id=f"re_{uuid.uuid4().hex[:8]}",
            room_id=log.room_id,
            read_date=log.read_date,
            point_id=log.point_id,
            time_label=log.time_label,
            photo_path=photo_with_dir,
            source=source,
            status='success',
            reading_value=reading_val,
            confidence=confidence,
            raw_text=raw_text[:200] if raw_text else None,
            model_type=current_model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
            model_raw_text=model_raw_text,
            created_at=datetime.now()
        )
        db.session.add(new_log)
        db.session.commit()

        # 更新或创建 MeterReading
        reading = MeterReading.query.filter_by(
            room_id=log.room_id,
            reading_date=log.read_date,
            point_id=log.point_id
        ).first()

        if reading:
            reading.reading_value = reading_val
            reading.updated_at = datetime.now()
            reading.updated_by = f'smart_{source}'
            reading.source = source
            reading.confidence = confidence
            reading.model_type = current_model
            reading.input_tokens = input_tokens
            reading.output_tokens = output_tokens
            reading.total_tokens = total_tokens
            reading.model_raw_text = model_raw_text
            reading.current_sync_log_id = new_log.id
            if not reading.photo_path:
                reading.photo_path = photo_with_dir
        else:
            reading = MeterReading(
                room_id=log.room_id,
                reading_date=log.read_date,
                point_id=log.point_id,
                reading_value=reading_val,
                updated_by=f'smart_{source}',
                source=source,
                confidence=confidence,
                model_type=current_model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                total_tokens=total_tokens,
                model_raw_text=model_raw_text,
                current_sync_log_id=new_log.id,
                photo_path=photo_with_dir
            )
            db.session.add(reading)

        db.session.commit()

        # 重新计算 DailyStat
        recalculate_from_date(log.room_id, log.read_date)
        print(f"[DEBUG] DailyStat 已重新计算: room_id={log.room_id}, date={log.read_date}")
        sys.stdout.flush()

        re_recognize_tasks[task_id]['status'] = 'completed'
        re_recognize_tasks[task_id]['result'] = {
            'id': reading.id,
            'reading_value': reading_val,
            'source': source,
            'model_type': current_model,
            'sync_log_id': new_log.id
        }

        print(f"[DEBUG] 重新识别完成: task_id={task_id}, reading={reading_val}")
        sys.stdout.flush()

    except Exception as e:
        import traceback
        traceback.print_exc()
        re_recognize_tasks[task_id]['status'] = 'failed'
        re_recognize_tasks[task_id]['error'] = str(e)
        print(f"[ERROR] 重新识别异常: {str(e)}")
        sys.stdout.flush()


# ========== 查询重新识别任务状态 ==========
@bp.route('/re_recognize_status/<task_id>', methods=['GET'])
def re_recognize_status(task_id):
    """查询重新识别任务状态"""
    task = re_recognize_tasks.get(task_id)
    if not task:
        return jsonify({'error': '任务不存在'}), 404

    return jsonify({
        'status': task['status'],
        'error': task.get('error'),
        'result': task.get('result'),
        'created_at': task.get('created_at')
    })

@bp.route('/recognize', methods=['POST'])
def recognize():
    """通用识别接口，支持电表和水表"""
    data = request.get_json()
    photo_base64 = data.get('photo_base64')
    resource_type = data.get('resource_type', 'electric')
    room_id = data.get('room_id')
    read_date = data.get('read_date')  # 可选
    point_id = data.get('point_id', 0)
    time_label = data.get('time_label', '')
    manual_reading = data.get('manual_reading')

    if not photo_base64 or not room_id:
        return jsonify({'error': '缺少参数'}), 400

    # 保存图片
    batch_id = str(uuid.uuid4())
    local_id = f"rec_{uuid.uuid4().hex[:8]}"
    photo_path = save_photo(photo_base64, batch_id, local_id)
    if not photo_path:
        return jsonify({'error': '图片保存失败'}), 500

    # 若手动输入，直接保存
    if manual_reading is not None:
        reading = float(manual_reading)
        source = 'manual'
        model_type = 'manual'
        input_tokens = output_tokens = total_tokens = None
        raw_text = None
        confidence = None
        error = None
        model_raw_text = None
        # 保存
        record_id = save_to_meter_readings(
            room_id, datetime.strptime(read_date, '%Y-%m-%d').date() if read_date else datetime.now().date(),
            point_id, reading, source, photo_path, confidence, batch_id, time_label,
            model_type, input_tokens, output_tokens, total_tokens, raw_text,
            resource_type=resource_type
        )
        return jsonify({'success': True, 'reading': reading, 'id': record_id, 'source': source})

    # 否则执行识别
    current_model = get_current_model()
    full_path = os.path.join(current_app.config['UPLOAD_FOLDER'], os.path.basename(photo_path))
    try:
        if current_model == 'llm':
            from utils.llm_client import ark_meter_recognize
            result = ark_meter_recognize(full_path)
            if result.get('success'):
                raw_text = result.get('raw_text', '')
                reading_val = float(result['reading'])
                source = 'llm'
                confidence = None
                model_raw_text = result.get('full_response', '')
                input_tokens = result.get('input_tokens')
                output_tokens = result.get('output_tokens')
                total_tokens = result.get('total_tokens')
                error = None
            else:
                return jsonify({'success': False, 'error': result.get('error', '识别失败')})
        else:
            from utils.ocr_client import scan_meter_image
            ocr_result = scan_meter_image(full_path)
            if not ocr_result['success']:
                return jsonify({'success': False, 'error': ocr_result.get('error')})
            raw_text = ocr_result['text']
            # 根据资源类型规整读数
            from utils.meter_processor import normalize_reading_by_type
            reading_val, norm_error = normalize_reading_by_type(raw_text, resource_type, 'mechanical')
            if norm_error:
                return jsonify({'success': False, 'error': norm_error})
            source = 'ai'
            confidence = ocr_result.get('confidence', 0.8)
            model_raw_text = None
            input_tokens = output_tokens = total_tokens = None
            error = None
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

    # 保存到数据库
    read_date_obj = datetime.strptime(read_date, '%Y-%m-%d').date() if read_date else datetime.now().date()
    record_id = save_to_meter_readings(
        room_id, read_date_obj, point_id, reading_val, source, photo_path, confidence, batch_id, time_label,
        current_model, input_tokens, output_tokens, total_tokens, raw_text,
        resource_type=resource_type
    )
    return jsonify({'success': True, 'reading': reading_val, 'id': record_id, 'source': source, 'confidence': confidence})