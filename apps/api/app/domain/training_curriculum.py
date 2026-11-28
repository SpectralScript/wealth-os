"""按能力依赖建议练习顺序，并登记各级独立成果。"""

from app.domain.research_training import TrainingStageRead, TrainingTrackRead
from app.domain.strategy_routing import StrategyFamily

STRATEGY_STAGES = ("T1", "T2", "T3", "T4", "T5", "T6")
TRACK_BY_FAMILY: dict[StrategyFamily, str] = {
    "fundamental_revaluation": "A",
    "sector_etf_rotation": "B",
    "leadership_momentum": "C",
    "market_rebound": "D",
    "stock_reversal": "E",
    "sentiment_events": "F",
}

STAGES = tuple(
    TrainingStageRead(code=code, title=title, task=task, criterion=criterion)
    for code, title, task, criterion in (
        (
            "foundation",
            "共同基础",
            "收益、概率、回归、风险、市场制度、技术指标及回测偏差。",
            "说明净收益口径、点时数据和一项偏差检查。",
        ),
        (
            "T1",
            "理论学习",
            "阐述盈利机制和适用环境。",
            "用自己的话解释收益来源，并提出明确反方观点。",
        ),
        (
            "T2",
            "历史案例",
            "复盘成功、失败及正常亏损。",
            "关联已复盘的案例，并说明结果与执行质量的区别。",
        ),
        (
            "T3",
            "规则量化",
            "写出可计算的信号、成交、持有和失效条件。",
            "记录阈值、时间和至少一个对照规则。",
        ),
        (
            "T4",
            "实证回测",
            "核对成交约束、净收益、费用和对照。",
            "关联来源有效的冻结历史持有研究，说明净优势证据及限制。",
        ),
        (
            "T5",
            "历史盲测",
            "在揭晓后续结果之前提交完整判断。",
            "关联本方向已完成盲测和复盘的历史案例。",
        ),
        (
            "T6",
            "前向纸面验证",
            "跟踪前向模拟成交和纪律。",
            "关联来源有效且已结算的前向持有研究，复核偏差与纪律。",
        ),
        (
            "portfolio",
            "多策略组合",
            "研究优势路由、风险暴露及共同资金约束。",
            "记录一组跨策略风险来源及归因复核。",
        ),
    )
)

TRACKS = tuple(
    TrainingTrackRead(code=code, title=title, topics=topics, goal=goal, prior=prior, stages=stages)
    for code, title, topics, goal, prior, stages in (
        (
            "foundations",
            "共同基础",
            "收益、概率、回归、风险、制度、指标和回测偏差",
            "建立六类策略共享的研究方法。",
            (),
            ("foundation",),
        ),
        (
            "B",
            "行业轮动研究",
            "行业指数、ETF、双动量、景气因子、市场风格",
            "检验行业主线与持续性。",
            ("foundations",),
            STRATEGY_STAGES,
        ),
        (
            "C",
            "主线趋势研究",
            "残差回归、相对强度、行业广度、突破与回踩",
            "比较趋势延续与末端过热。",
            ("B",),
            STRATEGY_STAGES,
        ),
        (
            "D",
            "市场修复研究",
            "回撤分位、市场广度、抛压衰竭、修复确认",
            "判断价格修复证据及其失败条件。",
            ("C",),
            STRATEGY_STAGES,
        ),
        (
            "A",
            "基本面与产业研究",
            "财报、盈利质量、预期差、产业生命周期、估值",
            "理解经营价值变化与市场预期之差，可与 B–D 并行。",
            ("foundations",),
            STRATEGY_STAGES,
        ),
        (
            "E",
            "错误定价研究",
            "统计反转、个股异常收益、事件影响、价值陷阱",
            "区分短期过度反应和长期价值下降。",
            ("B", "C", "D"),
            STRATEGY_STAGES,
        ),
        (
            "F",
            "市场微观结构研究",
            "情绪反馈、集合竞价、涨跌停、成交概率、隔夜风险",
            "解释短期行为溢价与成交选择偏差。",
            ("B", "C", "D"),
            STRATEGY_STAGES,
        ),
        (
            "portfolio",
            "多策略组合",
            "优势路由、组合风险、收益归因、迭代",
            "复查策略之间的共同风险和总体净收益。",
            ("A", "B", "C", "D", "E", "F"),
            ("portfolio",),
        ),
    )
)
TRACK_BY_CODE = {item.code: item for item in TRACKS}
