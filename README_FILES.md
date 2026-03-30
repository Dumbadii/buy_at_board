# 项目文件清单

## 核心策略文件

| 文件名 | 说明 | 状态 |
|--------|------|------|
| `limit_up_chase_strategy.py` | 核心策略实现文件 | ✅ 必须 |
| `stock_pool.csv` | 股票池配置文件 | ✅ 必须 |
| `README_LimitUpChaseStrategy.md` | 策略使用说明文档 | ✅ 必须 |

## 辅助工具文件

| 文件名 | 说明 | 状态 |
|--------|------|------|
| `start_strategy.py` | 策略启动脚本 | ✅ 保留 |
| `CHANGES_SUMMARY.md` | 修改记录文档 | ✅ 保留 |
| `stock_pool_demo.csv` | 股票池示例文件 | ✅ 保留 |

## 性能测试文件

| 文件名 | 说明 | 状态 |
|--------|------|------|
| `benchmark_performance.py` | 性能基准测试工具 | ✅ 保留 |
| `test_performance.py` | 策略性能测试脚本 | ✅ 保留 |

## 日志文件

| 文件名 | 说明 | 状态 |
|--------|------|------|
| `qmt_strategy_logs/` | 策略日志目录 | ✅ 保留 |
| `qmt_strategy_logs/LimitUpChaseStrategy.log` | 主策略日志 | ✅ 保留 |
| `qmt_strategy_logs/DebugPosition.log` | 持仓调试日志 | ✅ 保留 |

## 其他文件

| 文件名 | 说明 | 状态 |
|--------|------|------|
| `api` | API相关文件 | ✅ 保留 |
| `.claude/settings.local.json` | Claude配置 | ✅ 保留 |
| `FILE_ANALYSIS.md` | 文件分析报告 | ✅ 保留 |

## 已清理文件

以下类型的文件已被删除：
- 测试文件：`test_*.py`（共18个）
- 调试文件：`debug_*.py`
- 临时日志：`strategy.log`、`strategy_run.log`、`strategy_output.log`
- Python缓存：`__pycache__/`

## 使用说明

1. **核心运行**：使用 `limit_up_chase_strategy.py` 和 `stock_pool.csv`
2. **快速启动**：运行 `start_strategy.py`
3. **性能测试**：使用 `benchmark_performance.py` 和 `test_performance.py`
4. **查看日志**：检查 `qmt_strategy_logs/` 目录

当前目录已从30+个文件精简到12个核心文件，更加清晰易管理。