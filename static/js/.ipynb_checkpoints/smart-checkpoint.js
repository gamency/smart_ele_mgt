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