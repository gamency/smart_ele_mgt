// ========== 配置 ==========
const API_BASE = localStorage.getItem('api_base') || '';
const ROOM_CACHE_KEY = 'roomCache';
const RECORDS_KEY = 'smartRecords';
const SYNC_BATCH_PREFIX = 'sync_batch_';

// ========== 原始图片缓存（内存） ==========
let originalImageCache = {};

// ========== 图片压缩工具（仅用于存储） ==========
function compressImage(dataUrl, maxWidth = 400, maxHeight = 400, quality = 0.6) {
    return new Promise((resolve) => {
        const img = new Image();
        img.onload = function() {
            let width = img.width;
            let height = img.height;
            if (width > maxWidth || height > maxHeight) {
                const ratio = Math.min(maxWidth / width, maxHeight / height);
                width = Math.round(width * ratio);
                height = Math.round(height * ratio);
            }
            const canvas = document.createElement('canvas');
            canvas.width = width;
            canvas.height = height;
            const ctx = canvas.getContext('2d');
            ctx.drawImage(img, 0, 0, width, height);
            resolve(canvas.toDataURL('image/jpeg', quality));
        };
        img.src = dataUrl;
    });
}

// ========== 工具函数 ==========
function getPendingRecords() {
    return JSON.parse(localStorage.getItem(RECORDS_KEY) || '[]');
}

function savePendingRecords(records) {
    localStorage.setItem(RECORDS_KEY, JSON.stringify(records));
}

function getRoomById(id) {
    const rooms = JSON.parse(localStorage.getItem(ROOM_CACHE_KEY) || '[]');
    return rooms.find(r => r.id === id) || null;
}

function generateLocalId() {
    return Date.now() + '_' + Math.random().toString(36).slice(2,6);
}

function getNearestPointId(photoTime) {
    const minutes = photoTime.getHours() * 60 + photoTime.getMinutes();
    if (minutes >= 0 && minutes < 300) return { point_id: 1, label: '夜间' };
    if (minutes >= 300 && minutes < 660) return { point_id: 2, label: '上午' };
    if (minutes >= 660 && minutes < 810) return { point_id: 3, label: '中午' };
    if (minutes >= 810 && minutes < 990) return { point_id: 4, label: '下午' };
    if (minutes >= 990 && minutes < 1170) return { point_id: 5, label: '傍晚' };
    if (minutes >= 1170 && minutes < 1350) return { point_id: 6, label: '晚上' };
    return { point_id: 7, label: '深夜' };
}

function getPointName(pointId) {
    const map = {0:'00:00', 10:'10:00', 12:'12:00', 15:'15:00', 18:'18:00', 21:'21:00', 24:'24:00'};
    return map[pointId] || pointId;
}

// ========== 加载房间列表 ==========
async function loadRoomList() {
    try {
        const resp = await fetch(API_BASE + '/api/smart/rooms');
        const rooms = await resp.json();
        localStorage.setItem(ROOM_CACHE_KEY, JSON.stringify(rooms));
        populateRoomSelect(rooms);
        return rooms;
    } catch (e) {
        console.warn('加载房间列表失败，使用缓存', e);
        const cached = localStorage.getItem(ROOM_CACHE_KEY);
        if (cached) {
            const rooms = JSON.parse(cached);
            populateRoomSelect(rooms);
            return rooms;
        }
        return [];
    }
}

function populateRoomSelect(rooms) {
    const sel = document.getElementById('roomSelect');
    if (!sel) return;
    sel.innerHTML = '<option value="">— 请选择 —</option>';
    rooms.forEach(r => {
        const opt = document.createElement('option');
        opt.value = r.id;
        opt.textContent = r.name + (r.floor === 0 ? ' (公共)' : ` (${r.floor}层)`);
        sel.appendChild(opt);
    });
    sel.addEventListener('change', function() {
        const id = parseInt(this.value);
        if (id) {
            const room = getRoomById(id);
            const info = document.getElementById('roomInfo');
            if (room) {
                info.textContent = '上次读数：' + (room.last_reading !== null ? room.last_reading + ' 度' : '无');
            }
        } else {
            document.getElementById('roomInfo').textContent = '上次读数：--';
        }
    });
}

// ========== 添加记录（异步，存储压缩版 + 缓存原图） ==========
async function addRecord(record) {
    try {
        let records = getPendingRecords();
        const localId = generateLocalId();
        
        // ✅ 确保 room_id 被保留
        const newRecord = {
            local_id: localId,
            room_id: record.room_id,          // 关键
            read_date: record.read_date,
            read_time: record.read_time || '',
            point_id: record.point_id || 0,
            time_label: record.time_label || '',
            photo_base64: record.photo_base64,
            manual_reading: record.manual_reading || null,
            status: record.status || 'pending_ocr',
            resource_type: record.resource_type || 'electric',
            synced: false
        };

        // 缓存原始图片
        if (newRecord.photo_base64) {
            originalImageCache[localId] = newRecord.photo_base64;
            const compressed = await compressImage(newRecord.photo_base64, 400, 400, 0.6);
            newRecord.photo_base64 = compressed;
        }

        // 限制未同步记录数量
        const MAX_RECORDS = 10;
        const unsynced = records.filter(r => !r.synced);
        if (unsynced.length >= MAX_RECORDS) {
            const sorted = unsynced.sort((a, b) => a.local_id.localeCompare(b.local_id));
            const oldest = sorted[0];
            const index = records.findIndex(r => r.local_id === oldest.local_id);
            if (index !== -1) {
                delete originalImageCache[oldest.local_id];
                records.splice(index, 1);
            }
        }

        records.push(newRecord);
        savePendingRecords(records);
        if (window.renderPendingList) window.renderPendingList();
    } catch (e) {
        alert('保存失败：' + e.message);
        console.error('addRecord 失败:', e);
        throw e;
    }
}

// ========== 同步记录（使用原始图片） ==========
async function syncRecords() {
    const records = getPendingRecords();
    const pending = records.filter(r => !r.synced);
    if (pending.length === 0) {
        alert('没有待同步的记录');
        return;
    }

    const btn = document.getElementById('syncBtn');
    btn.disabled = true;
    btn.textContent = '⏳ 同步中...';
    document.getElementById('syncStatus').textContent = '⏳ 同步中...';

    try {
        const syncData = pending.map(r => {
            const data = { ...r };
            if (originalImageCache[r.local_id]) {
                data.photo_base64 = originalImageCache[r.local_id];
            }
            return data;
        });

        const resp = await fetch(API_BASE + '/api/smart/batch_sync', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({ records: syncData })
        });
        const result = await resp.json();
        if (result.batch_id) {
            localStorage.setItem(SYNC_BATCH_PREFIX + result.batch_id, JSON.stringify(result));
            const updated = records.map(r => {
                const res = result.results.find(item => item.local_id === r.local_id);
                if (res) {
                    r.synced = true;
                    r.server_id = res.id || null;
                    r.error = res.error || null;
                    if (res.reading !== undefined) r.reading = res.reading;
                }
                return r;
            });
            savePendingRecords(updated);
            // 清理缓存
            pending.forEach(r => delete originalImageCache[r.local_id]);
            document.getElementById('syncStatus').textContent = '✅ 同步成功！跳转复核...';
            window.location.href = API_BASE + '/api/smart/review?batch_id=' + result.batch_id;
        } else {
            throw new Error(result.error || '同步失败');
        }
    } catch (e) {
        alert('同步失败：' + e.message);
        document.getElementById('syncStatus').textContent = '❌ 同步失败，请重试';
    } finally {
        btn.disabled = false;
        btn.textContent = '🔄 一键同步';
    }
}

// ========== 拍照事件绑定（统一入口） ==========
function setupFileInput() {
    const fileInput = document.getElementById('fileInput');
    const cameraArea = document.getElementById('cameraArea');

    if (!fileInput || !cameraArea) return;

    // 移除旧监听避免重复绑定
    cameraArea.removeEventListener('click', cameraArea._clickHandler);
    fileInput.removeEventListener('change', fileInput._changeHandler);

    cameraArea._clickHandler = function() {
        const roomId = parseInt(document.getElementById('roomSelect').value);
        if (!roomId) {
            alert('请先选择房间');
            return;
        }
        // 全局变量 currentRoomId 和 currentResourceType 需要在页面中定义
        if (typeof currentRoomId !== 'undefined') {
            window.currentRoomId = roomId;
        } else {
            currentRoomId = roomId;
        }
        fileInput.click();
    };
    cameraArea.addEventListener('click', cameraArea._clickHandler);

    fileInput._changeHandler = function(e) {
        const file = e.target.files[0];
        if (!file) return;
        const reader = new FileReader();
        reader.onload = function(ev) {
            // 全局变量 rawImageData, croppedImageData, currentModel 需在页面中定义
            rawImageData = ev.target.result;
            if (currentModel === 'llm') {
                croppedImageData = rawImageData;
                if (typeof showConfirmModal === 'function') showConfirmModal(croppedImageData);
            } else {
                if (typeof showCropModal === 'function') showCropModal(rawImageData);
            }
        };
        reader.readAsDataURL(file);
        fileInput.value = '';
    };
    fileInput.addEventListener('change', fileInput._changeHandler);
}