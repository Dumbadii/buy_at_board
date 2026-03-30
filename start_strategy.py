#!/usr/bin/env python3
"""
策略启动器 - 带有 QMT 连接诊断
"""

import os
import sys
import time
import subprocess
from datetime import datetime

def find_qmt_paths():
    """查找可能的 QMT 路径"""
    drives = ['C:', 'D:']
    brokers = ['国金证券', '华西证券', '华鑫证券', '中泰证券', '华泰证券']
    paths = []

    for drive in drives:
        for broker in brokers:
            path = f"{drive}\\{broker}QMT交易端\\userdata_mini"
            if os.path.exists(path):
                paths.append(path)
    return paths

def test_connection(qmt_path):
    """测试 QMT 连接"""
    try:
        # 延迟导入，避免在测试前就报错
        from xtquant.xttrader import XtQuantTrader
        from xtquant.xttype import StockAccount

        print(f"正在测试连接: {qmt_path}")
        xt_trader = XtQuantTrader(qmt_path, 456)
        xt_trader.start()
        result = xt_trader.connect()
        return result == 0
    except Exception as e:
        print(f"连接异常: {e}")
        return False

def main():
    print("=== 策略启动器 ===")
    print(f"时间: {datetime.now()}")

    # 1. 检查当前配置的路径
    current_path = r"D:\国金证券QMT交易端\userdata_mini"
    print(f"\n1. 当前配置的 QMT 路径: {current_path}")

    if os.path.exists(current_path):
        print("   ✓ 路径存在")
        if test_connection(current_path):
            print("   ✓ 连接成功！")
            print("\n正在启动策略...")
            # 使用当前配置启动策略
            os.system("python limit_up_chase_strategy.py")
            return
        else:
            print("   ✗ 连接失败")
    else:
        print("   ✗ 路径不存在")

    # 2. 自动查找其他路径
    print("\n2. 正在查找其他可能的 QMT 路径...")
    paths = find_qmt_paths()

    if paths:
        print(f"   找到 {len(paths)} 个可能的路径:")
        for path in paths:
            print(f"   - {path}")
            if test_connection(path):
                print(f"     ✓ {path} 连接成功！")
                print(f"\n   请修改策略文件中的 QMT_PATH 为:")
                print(f"   QMT_PATH = r\"{path}\"")
                return
            else:
                print(f"     ✗ 连接失败")
    else:
        print("   未找到其他可能的 QMT 路径")

    # 3. 手动指导
    print("\n3. 手动查找 QMT 路径:")
    print("   a) 确保 QMT 交易端已启动并登录")
    print("   b) 按 Ctrl+Shift+Esc 打开任务管理器")
    print("   c) 找到 xiadan.exe 进程")
    print("   d) 右键 → 打开文件位置")
    print("   e) 复制 userdata_mini 目录的完整路径")
    print("   f) 修改策略文件中的 QMT_PATH 变量")

    # 4. 交互式输入
    print("\n4. 或者直接输入 QMT 路径:")
    qmt_path = input("   QMT 路径 (userdata_mini 的完整路径): ").strip()

    if qmt_path and os.path.exists(qmt_path):
        print(f"\n   正在测试: {qmt_path}")
        if test_connection(qmt_path):
            print("   ✓ 连接成功！")
            print(f"\n   请将策略文件中的 QMT_PATH 改为:")
            print(f"   QMT_PATH = r\"{qmt_path}\"")
        else:
            print("   ✗ 连接失败")
            print("   请确保 QMT 已登录，然后重试")
    else:
        print("   路径不存在或输入为空")

    print("\n=== 诊断完成 ===")

if __name__ == '__main__':
    main()