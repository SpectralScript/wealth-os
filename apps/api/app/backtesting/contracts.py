"""研究与双引擎结果契约的轻量常量。

该模块不能导入 numpy、pandas、vectorbt 或执行引擎，供 API、Broker Worker
等控制面安全复用契约版本，而不在进程启动时加载研究运行时。
"""

ENGINE_COMPARISON_CONTRACT = "wealthquant-engine-comparison-v1"
VALIDATION_ENGINE_VERSION = "wealthquant-walk-forward-validation-v2"
TARGET_WEIGHT_CONTRACT = "wealthquant-vectorized-target-weights-v1"
VECTOR_SCAN_ENGINE = "vectorbt-target-weight-scan-v1"
POINT_IN_TIME_AUDIT_CONTRACT = "wealthquant-point-in-time-prefix-audit-v1"
SIGNAL_COMPARISON_CONTRACT = "wealthquant-target-weight-signal-comparison-v1"
