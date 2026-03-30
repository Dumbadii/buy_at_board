# 文件分析报告

## 核心文件（必须保留）

### 策略主文件
- `limit_up_chase_strategy.py` - 核心策略实现文件
- `stock_pool.csv` - 股票池配置文件
- `README_LimitUpChaseStrategy.md` - 策略使用说明文档

### 辅助工具文件
- `start_strategy.py` - 策略启动脚本
- `CHANGES_SUMMARY.md` - 修改记录文档

### 性能测试文件
- `benchmark_performance.py` - 性能基准测试工具
- `test_performance.py` - 策略性能测试

## 测试/调试文件（可删除）

### 功能测试文件（保留最新1-2个即可）
- `test_*.py` - 各类功能测试文件
- `debug_*.py` - 调试专用文件
- `demo_*.py` - 演示文件
- `verify_*.py` - 验证文件
- `check_*.py` - 检查工具文件

### 日志文件（可清理）
- `strategy.log` - 策略运行日志
- `strategy_run.log` - 策略运行日志
- `strategy_output.log` - 策略输出日志
- `qmt_strategy_logs/` - 日志目录（保留最新日志即可）

### 临时文件
- `__pycache__/` - Python缓存文件
- 各种临时测试输出文件

## 建议保留的核心文件清单

```
limit_up_chase_strategy.py     # 核心策略文件
stock_pool.csv                 # 股票池配置
README_LimitUpChaseStrategy.md # 使用说明
start_strategy.py             # 启动脚本
CHANGES_SUMMARY.md            # 修改记录
benchmark_performance.py      # 性能测试工具
test_performance.py           # 策略性能测试
stock_pool_demo.csv           # 股票池示例
qmt_strategy_logs/            # 日志目录（保留）
```