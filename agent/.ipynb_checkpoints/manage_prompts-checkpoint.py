#!/usr/bin/env python3
# manage_prompts.py
"""
Prompt 管理命令行工具
"""

import sys
import os
from pathlib import Path

sys.path.insert(0, os.getcwd())

from agent.prompt_manager import PromptManager


def main():
    pm = PromptManager()
    
    print("="*60)
    print("📚 Prompt 管理")
    print("="*60)
    
    print("\n📋 Personas:")
    for name in pm.list_personas():
        print(f"  - {name}")
    
    print("\n📋 Sections:")
    for name in pm.list_sections():
        section = pm.get_section(name)
        print(f"  - {name} (order: {section.get('order', 0)})")
    
    print("\n📋 Templates:")
    for name in pm.list_templates():
        print(f"  - {name}")
    
    print("\n📋 Variables:")
    for name, config in pm.get_all_variables().items():
        print(f"  - {name}: {config.get('description', '')}")
    
    print("\n💡 使用: python manage_prompts.py")


if __name__ == "__main__":
    main()