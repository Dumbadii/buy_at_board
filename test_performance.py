#!/usr/bin/env python3
"""测试优化后的性能"""

import time
import sys
sys.path.append('.')

from datetime import datetime, time as time_module
from limit_up_chase_strategy import LimitUpChaseStrategy
from xtquant.xttype import StockAccount
from xtquant.xttrader import XtQuantTrader

# 模拟tick数据
mock_tick = {
    'time': int(time.time() * 1000),
    'lastPrice': 10.0,
    'open': 9.5,
    'high': 10.2,
    'low': 9.3,
    'lastClose': 9.09,  # 涨停价
    'amount': 1000000,
    'volume': 10000,
    'pvolume': 1000000,
    'stockStatus': 3,
    'askPrice': [10.0, 10.01, 10.02, 10.03, 10.04],
    'bidPrice': [9.99, 9.98, 9.97, 9.96, 9.95],
    'askVol': [100, 200, 300, 400, 500],
    'bidVol': [500, 400, 300, 200, 100]
}

def test_performance():
    """测试策略性能"""
    print("=== 策略性能测试 ===")

    # 创建策略实例
    strategy = LimitUpChaseStrategy()

    # 测试股票
    test_stocks = ['000001.SZ', '000002.SZ', '600000.SH', '600001.SH', '300001.SZ']

    print(f"测试股票数量: {len(test_stocks)}")
    print("开始性能测试...")

    # 模拟收到多个tick
    total_time = 0
    min_time = float('inf')
    max_time = 0

    for i in range(100):  # 测试100次
        start_time = time.perf_counter()

        # 模拟收到多个股票的tick数据
        for stock in test_stocks:
            # 模拟不同格式
            if i % 3 == 0:
                # 格式1: 直接字典
                data = {stock: mock_tick}
            elif i % 3 == 1:
                # 格式2: list包装
                data = {stock: [mock_tick]}
            else:
                # 格式3: 列表格式
                data = [{'code': stock, **mock_tick}]

            # 调用回调函数
            if strategy.strategy_state == 2:  # SELECT_STOCK状态
                strategy._on_tick_select(data)

        end_time = time.perf_counter()
        elapsed = (end_time - start_time) * 1000  # 转换为毫秒

        total_time += elapsed
        min_time = min(min_time, elapsed)
        max_time = max(max_time, elapsed)

        if i % 10 == 0:
            print(f"第{i+1}轮: {elapsed:.2f}ms")

    avg_time = total_time / 100

    print(f"\n=== 性能测试结果 ===")
    print(f"总测试次数: 100")
    print(f"总耗时: {total_time:.2f}ms")
    print(f"平均响应时间: {avg_time:.2f}ms")
    print(f"最快响应: {min_time:.2f}ms")
    print(f"最慢响应: {max_time:.2f}ms")

    # 性能评估
    print(f"\n=== 性能评估 ===")
    if avg_time < 50:
        print("✓ 优秀：平均响应时间 < 50ms")
    elif avg_time < 100:
        print("✓ 良好：平均响应时间 < 100ms")
    elif avg_time < 500:
        print("⚠ 一般：平均响应时间 < 500ms")
    else:
        print("⚠ 警告：平均响应时间 > 500ms，需要优化")

    # 与之前4秒延迟对比
    print(f"\n=== 与之前对比 ===")
    print(f"之前延迟: 4000ms")
    print(f"现在平均: {avg_time:.2f}ms")
    print(f"性能提升: {4000/avg_time:.1f}倍")

if __name__ == '__main__':
    test_performance()