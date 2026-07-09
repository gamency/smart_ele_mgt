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
}

// ========== 添加记录（改动点：限制最多10条） ==========
function addRecord(record) {
    let records = getPendingRecords();
    
    // ----- 改动开始 -----
    // 限制最多保存 10 条未同步的记录
    const MAX_RECORDS = 10;
    
    // 先过滤出未同步的记录
    const unsynced = records.filter(r => !r.synced);
    // 如果未同步记录已经达到上限，删除最旧的（按时间戳排序）
    if (unsynced.length >= MAX_RECORDS) {
        // 按 local_id（时间戳）排序，删除最旧的一条
        const sorted = unsynced.sort((a, b) => a.local_id.localeCompare(b.local_id));
        const oldest = sorted[0];
        // 从 records 中移除 oldest
        const index = records.findIndex(r => r.local_id === oldest.local_id);
        if (index !== -1) {
            records.splice(index, 1);
            console.log(`⚠️ 已删除最旧记录 (${oldest.local_id})，腾出空间`);
        }
    }
    // ----- 改动结束 -----
    
    record.local_id = generateLocalId();
    record.synced = false;
    records.push(record);
    savePendingRecords(records);
    
    if (window.renderPendingList) window.renderPendingList();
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
            // 保存批次数据
            localStorage.setItem(SYNC_BATCH_PREFIX + result.batch_id, JSON.stringify(result));
            // 更新本地记录：标记已同步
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

// ========== 清理所有记录 ==========
function clearAll() {
    if (confirm('确定清空所有本地记录？')) {
        localStorage.removeItem(RECORDS_KEY);
        if (window.renderPendingList) window.renderPendingList();
        if (window.updateCount) window.updateCount();
    }
}

// ========== 归属规则 ==========
function getNearestPointId(photoTime) {
    const minutes = photoTime.getHours() * 60 + photoTime.getMinutes();
    if (minutes >= 0 && minutes < 300) return 0;
    if (minutes >= 300 && minutes < 660) return 10;
    if (minutes >= 660 && minutes < 810) return 12;
    if (minutes >= 810 && minutes < 990) return 15;
    if (minutes >= 990 && minutes < 1170) return 18;
    if (minutes >= 1170 && minutes < 1350) return 21;
    if (minutes >= 1350 && minutes <= 1440) return 24;
    return 0;
}

function getPointName(pointId) {
    const map = {0:'00:00', 10:'10:00', 12:'12:00', 15:'15:00', 18:'18:00', 21:'21:00', 24:'24:00'};
    return map[pointId] || pointId;
}

// ========== 页面加载初始化 ==========
document.addEventListener('DOMContentLoaded', function() {
    loadRoomList();
    if (document.getElementById('pendingItems')) {
        // 如果存在 renderPendingList，它会被调用
    }
});