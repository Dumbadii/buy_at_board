#!/usr/bin/env python3
"""
性能基准测试 - 测量从收到tick到下单的时间延迟
"""

import time
import statistics
from datetime import datetime

class PerformanceBenchmark:
    """性能基准测试类"""

    def __init__(self):
        self.timings = []
        self.start_time = None
        self.end_time = None

    def start_timer(self):
        """开始计时"""
        self.start_time = time.perf_counter()

    def stop_timer(self):
        """停止计时"""
        self.end_time = time.perf_counter()
        elapsed = (self.end_time - self.start_time) * 1000  # 转换为毫秒
        self.timings.append(elapsed)
        return elapsed

    def get_stats(self):
        """获取统计信息"""
        if not self.timings:
            return None

        return {
            'count': len(self.timings),
            'min_ms': min(self.timings),
            'max_ms': max(self.timings),
            'avg_ms': statistics.mean(self.timings),
            'median_ms': statistics.median(self.timings),
            'p95_ms': statistics.quantiles(self.timings, n=20)[18],  # 95分位数
            'p99_ms': statistics.quantiles(self.timings, n=100)[98],  # 99分位数
        }

    def reset(self):
        """重置计时器"""
        self.timings = []
        self.start_time = None
        self.end_time = None

    def print_report(self):
        """打印性能报告"""
        stats = self.get_stats()
        if not stats:
            print("没有数据")
            return

        print("\n=== 性能基准测试报告 ===")
        print(f"测试次数: {stats['count']}")
        print(f"最快响应: {stats['min_ms']:.2f}ms")
        print(f"最慢响应: {stats['max_ms']:.2f}ms")
        print(f"平均响应: {stats['avg_ms']:.2f}ms")
        print(f"中位数响应: {stats['median_ms']:.2f}ms")
        print(f"95分位数: {stats['p95_ms']:.2f}ms")
        print(f"99分位数: {stats['p99_ms']:.2f}ms")

        # 性能建议
        print("\n=== 性能建议 ===")
        if stats['avg_ms'] < 100:
            print("✓ 优秀：平均响应时间 < 100ms")
        elif stats['avg_ms'] < 500:
            print("✓ 良好：平均响应时间 < 500ms")
        elif stats['avg_ms'] < 1000:
            print("⚠ 一般：平均响应时间 < 1s，建议优化")
        else:
            print("⚠ 警告：平均响应时间 > 1s，需要立即优化")

        if stats['p95_ms'] > 1000:
            print("⚠ 95分位数 > 1s，存在严重延迟波动")

# 全局性能监控实例
perf_monitor = PerformanceBenchmark()

def benchmark_tick_to_order(func):
    """装饰器：测量从tick到下单的时间"""
    def wrapper(*args, **kwargs):
        # 开始计时
        perf_monitor.start_timer()

        # 执行原函数
        result = func(*args, **kwargs)

        # 停止计时
        elapsed = perf_monitor.stop_timer()
        print(f"[性能] 本次操作耗时: {elapsed:.2f}ms")

        # 每100次打印一次统计
        if len(perf_monitor.timings) % 100 == 0:
            perf_monitor.print_report()

        return result
    return wrapper

# 使用示例：
# @benchmark_tick_to_order
# def process_tick_and_buy(stock_code, tick):
#     # 原函数逻辑
#     pass

if __name__ == '__main__':
    # 模拟测试
    print("=== 性能基准测试 ===")

    # 模拟一些操作时间
    for i in range(50):
        perf_monitor.start_timer()
        time.sleep(0.001 * (1 + i * 0.01))  # 1-1.5ms递增
        elapsed = perf_monitor.stop_timer()

    perf_monitor.print_report()}

    # 重置并测试另一种模式
    perf_monitor.reset()

    # 模拟异步操作
    for i in range(20):
        perf_monitor.start_timer()
        # 模拟异步操作
        time.sleep(0.0005)  # 0.5ms
        elapsed = perf_monitor.stop_timer()

    print("\n=== 异步模式测试 ===")
    perf_monitor.print_report()