// ========== 配置 ==========
const API_BASE = localStorage.getItem('api_base') || '';
const ROOM_CACHE_KEY = 'roomCache';
const RECORDS_KEY = 'smartRecords';
const SYNC_BATCH_PREFIX = 'sync_batch_';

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

// ===== 归属规则（返回对象，包含 point_id 和 label） =====
function getNearestPointId(photoTime) {
    const minutes = photoTime.getHours() * 60 + photoTime.getMinutes();
    if (minutes >= 0 && minutes < 300) return { point_id: 1, label: '夜间' };
    if (minutes >= 300 && minutes < 660) return { point_id: 2, label: '上午' };
    if (minutes >= 660 && minutes < 810) return { point_id: 3, label: '中午' };
    if (minutes >= 810 && minutes < 990) return { point_id: 4, label: '下午' };
    if (minutes >= 990 && minutes < 1170) return { point_id: 5, label: '傍晚' };
    if (minutes >= 1170 && minutes < 1350) return { point_id: 6, label: '晚上' };
    if (minutes >= 1350 && minutes <= 1440) return { point_id: 7, label: '深夜' };
    return { point_id: 1, label: '夜间' }; // 兜底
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
                info.textContent = '上月读数：' + (room.last_reading !== null ? room.last_reading + ' 度' : '无');
            }
        } else {
            document.getElementById('roomInfo').textContent = '上月读数：--';
        }
    });
}

// ========== 添加记录（带错误处理） ==========
function addRecord(record) {
    try {
        let records = getPendingRecords();
        // 限制最多10条未同步记录
        const MAX_RECORDS = 10;
        const unsynced = records.filter(r => !r.synced);
        if (unsynced.length >= MAX_RECORDS) {
            const sorted = unsynced.sort((a, b) => a.local_id.localeCompare(b.local_id));
            const oldest = sorted[0];
            const index = records.findIndex(r => r.local_id === oldest.local_id);
            if (index !== -1) {
                records.splice(index, 1);
                console.warn('⚠️ 已删除最旧的未同步记录，腾出空间');
            }
        }
        record.local_id = generateLocalId();
        record.synced = false;
        // ===== 关键：确保 resource_type 有默认值 =====
        if (record.resource_type === undefined) {
            record.resource_type = 'electric';
        }
        records.push(record);
        savePendingRecords(records);
        if (window.renderPendingList) window.renderPendingList();
    } catch (e) {
        alert('保存失败：' + e.message + '\n请检查 localStorage 空间是否充足');
        console.error('addRecord 失败:', e);
        throw e;
    }
}

// ========== 同步记录 ==========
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
        const resp = await fetch(API_BASE + '/api/smart/batch_sync', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({ records: pending })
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