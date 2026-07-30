"""只依赖新数据平台端口的隔离业务消费者。"""

from app.application.data_consumers.backtesting import (
    BacktestDataConsumer,
    SandboxExecutionPolicy,
    SandboxMount,
)
from app.application.data_consumers.foundation import (
    ConsumerArtifact,
    ConsumerArtifactRepository,
    ConsumerDataError,
    ConsumerDataQueryPort,
    ConsumerDataRequest,
    FrozenConsumerDataset,
    evidence_map,
    load_required_inputs,
)
from app.application.data_consumers.impact import (
    ConsumerArtifactReadPort,
    ConsumerDashboardProjection,
    ConsumerImpact,
    ConsumerImpactProjector,
    ConsumerProjectionItem,
)
from app.application.data_consumers.performance import PerformanceDataConsumer
from app.application.data_consumers.research import ResearchDataConsumer
from app.application.data_consumers.risk import RiskDataConsumer
from app.application.data_consumers.trading import (
    TradingDataConsumer,
)

__all__ = (
    "ConsumerArtifact",
    "ConsumerArtifactReadPort",
    "ConsumerArtifactRepository",
    "ConsumerDashboardProjection",
    "ConsumerDataError",
    "ConsumerDataQueryPort",
    "ConsumerDataRequest",
    "FrozenConsumerDataset",
    "BacktestDataConsumer",
    "ConsumerImpact",
    "ConsumerImpactProjector",
    "ConsumerProjectionItem",
    "PerformanceDataConsumer",
    "ResearchDataConsumer",
    "RiskDataConsumer",
    "SandboxExecutionPolicy",
    "SandboxMount",
    "TradingDataConsumer",
    "evidence_map",
    "load_required_inputs",
)
