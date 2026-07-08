const STORAGE_KEY = 'smartRecords';
let roomCache = [];

// 加载房间列表（出门前从后端获取）
async function loadRooms() {
    const res = await fetch('/api/rooms');
    roomCache = await res.json();
    localStorage.setItem('roomCache', JSON.stringify(roomCache));
}

// 存储新记录
function addRecord(record) {
    let records = JSON.parse(localStorage.getItem(STORAGE_KEY) || '[]');
    records.push(record);
    localStorage.setItem(STORAGE_KEY, JSON.stringify(records));
}

// 同步
async function syncRecords() {
    const records = JSON.parse(localStorage.getItem(STORAGE_KEY) || '[]');
    const pending = records.filter(r => !r.synced);
    if (pending.length === 0) return;
    const resp = await fetch('/api/smart/batch_sync', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({records: pending})
    });
    const result = await resp.json();
    // 更新本地记录 synced 状态，处理错误
    // ...
}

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
    // 触发一次初始
    if (sel.value) sel.dispatchEvent(new Event('change'));
}

// ========== 添加记录 ==========
function addRecord(record) {
    let records = getPendingRecords();
    record.local_id = generateLocalId();
    record.synced = false;
    // 转换 photo_base64 可能过大，但 localstorage 存储
    records.push(record);
    savePendingRecords(records);
    // 触发更新事件
    if (window.renderPendingList) window.renderPendingList();
}

// ========== 同步 ==========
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
            // 保存批次数据到localStorage，供复核页面使用
            localStorage.setItem(SYNC_BATCH_PREFIX + result.batch_id, JSON.stringify(result));
            // 更新本地记录：标记已同步，记录server_id，错误信息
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
            // 跳转到复核页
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

// 页面加载时自动加载房间列表
document.addEventListener('DOMContentLoaded', function() {
    loadRoomList();
    if (document.getElementById('pendingItems')) {
        renderPendingList();
    }
});

// ========== 归属规则配置 ==========
const POINT_RULES = [
    { point_id: 1, label: '夜间用电', start: 0, end: 300 },      // 00:00
    { point_id: 2, label: '上午空闲', start: 300, end: 660 },    // 10:00
    { point_id: 3, label: '中午休息', start: 660, end: 810 },    // 12:00
    { point_id: 4, label: '下午工作', start: 810, end: 990 },    // 15:00
    { point_id: 5, label: '晚上高峰', start: 990, end: 1170 },   // 18:00
    { point_id: 6, label: '晚间活动', start: 1170, end: 1350 },  // 21:00
    { point_id: 7, label: '夜间睡眠', start: 1350, end: 1440 },  // 24:00
];

function getNearestPointId(photoTime) {
    const minutes = photoTime.getHours() * 60 + photoTime.getMinutes();
    for (let rule of POINT_RULES) {
        if (minutes >= rule.start && minutes < rule.end) {
            return rule;
        }
    }
    // 兜底：返回00:00
    return POINT_RULES[0];
}

// 转换 point_id 为对应的 point_name（用于显示）
function getPointName(pointId) {
    const map = {1:'00:00', 2:'10:00', 3:'12:00', 4:'15:00', 5:'18:00', 6:'21:00', 7:'24:00'};
    return map[pointId] || pointId;
}

// 暴露到全局
window.getNearestPointId = getNearestPointId;
window.getPointName = getPointName;