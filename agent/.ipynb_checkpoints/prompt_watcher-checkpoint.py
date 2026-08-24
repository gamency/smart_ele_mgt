# agent/prompt_watcher.py
"""
Prompt 文件热更新监控
"""

import time
from pathlib import Path
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler


class PromptChangeHandler(FileSystemEventHandler):
    def __init__(self, callback):
        self.callback = callback
    
    def on_modified(self, event):
        if event.is_file and event.src_path.endswith(('.yaml', '.md')):
            print(f"📝 Prompt 文件变更: {event.src_path}")
            self.callback()


def watch_prompts(prompts_dir='agent/prompts', callback=None):
    """启动 Prompt 文件监控"""
    path = Path(prompts_dir)
    if not path.exists():
        print(f"⚠️ Prompt 目录不存在: {prompts_dir}")
        return
    
    event_handler = PromptChangeHandler(callback or (lambda: print("Prompt 已更新，请手动重新加载")))
    observer = Observer()
    observer.schedule(event_handler, str(path), recursive=True)
    observer.start()
    print(f"✅ Prompt 监控已启动: {prompts_dir}")
    return observer