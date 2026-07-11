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
    const rules = [
        { point_id: 0, label: '夜间', start: 0, end: 300 },      // 00:00~05:00
        { point_id: 10, label: '上午', start: 300, end: 660 },   // 05:00~11:00
        { point_id: 12, label: '中午', start: 660, end: 810 },   // 11:00~13:30
        { point_id: 15, label: '下午', start: 810, end: 990 },   // 13:30~16:30
        { point_id: 18, label: '傍晚', start: 990, end: 1170 },  // 16:30~19:30
        { point_id: 21, label: '晚上', start: 1170, end: 1350 }, // 19:30~22:30
        { point_id: 24, label: '深夜', start: 1350, end: 1440 }  // 22:30~24:00
    ];
    for (let rule of rules) {
        if (minutes >= rule.start && minutes < rule.end) {
            return rule;
        }
    }
    // 兜底
    return rules[0];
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
        records.push(record);
        savePendingRecords(records);
        if (window.renderPendingList) window.renderPendingList();
    } catch (e) {
        alert('保存失败：' + e.message + '\n请检查 localStorage 空间是否充足');
        console.error('addRecord 失败:', e);
        throw e; // 让上层捕获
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