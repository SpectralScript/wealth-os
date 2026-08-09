from __future__ import annotations

from dataclasses import dataclass
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.time import now_china
from app.models import WorkflowApproval, WorkflowAuditEvent, WorkflowRun, WorkflowTask
from app.schemas.workflow import (
    WorkflowApprovalDecisionCreate,
    WorkflowCatalogItemRead,
    WorkflowCatalogStepRead,
    WorkflowRunCreate,
    WorkflowRunStatusUpdate,
    WorkflowRunSummaryRead,
    WorkflowTaskUpdate,
)


@dataclass(frozen=True)
class StepTemplate:
    title: str
    description: str
    execution_mode: str = "HUMAN_IN_LOOP"
    planned_actor: str = "WealthOS + Human"


@dataclass(frozen=True)
class WorkflowTemplate:
    name: str
    purpose: str
    result_location: str
    steps: tuple[StepTemplate, ...]


def _step(
    title: str,
    description: str,
    mode: str = "HUMAN_IN_LOOP",
    actor: str = "WealthOS + Human",
) -> StepTemplate:
    return StepTemplate(title, description, mode, actor)


WORKFLOW_TEMPLATES: dict[str, WorkflowTemplate] = {
    "WA-WF-01": WorkflowTemplate(
        "资金与战略配置",
        "确认资金边界、长期目标、风险预算与战略配置。",
        "组合 / 战略与政策",
        (
            _step("确认触发", "记录变化、影响对象、问题与截至时间。", "AUTOMATED", "核心服务"),
            _step("核对资本事实", "区分已确认事实、估计、未知与敏感信息。"),
            _step("明确目标与约束", "记录目标、期限、流动性、风险承受与禁止事项。"),
            _step(
                "形成方案", "比较可投资资本、风险预算与战略配置候选。", "AUTOMATED", "组合 / 风险"
            ),
            _step(
                "冲突检查", "检查目标、流动性、风险预算与现行政策冲突。", "AUTOMATED", "规则引擎"
            ),
            _step("人工决定", "批准、拒绝、要求修改或等待。", "HUMAN_IN_LOOP", "Human"),
            _step("发布与安排复核", "更新正式政策或保留候选并设定复核日。"),
        ),
    ),
    "WA-WF-02": WorkflowTemplate(
        "信息情报",
        "接收、核验、拆分并路由公告、新闻、政策和事件。",
        "研究 / 来源与事件",
        (
            _step(
                "收件",
                "登记材料、对象、来源、用途和三个时间。",
                "AUTOMATED",
                "外部集成 / WealthData",
            ),
            _step(
                "去重与授权检查", "确认材料是否重复、可保存和可引用。", "AUTOMATED", "WealthData"
            ),
            _step(
                "来源与时间核验",
                "定位原始出处并核对发布日、事件日和 as_of。",
                "AUTOMATED",
                "研究 / WealthData",
            ),
            _step("内容拆分", "分开事实、观点、预测、冲突和未知。"),
            _step("形成事件或证据候选", "关联对象、假设、质量与限制。"),
            _step("判断重要性", "判断是否影响状态、风险、研究或决定。"),
            _step("分发或关闭", "只选择一个下游工作流，或记录无需行动。", "AUTOMATED", "核心服务"),
        ),
    ),
    "WA-WF-03": WorkflowTemplate(
        "深度研究",
        "围绕可证伪问题建立来源、证据、假设和研究结论。",
        "研究 / 研究结论",
        (
            _step("定义问题", "固定对象、用途、范围、截至时间与停止条件。"),
            _step("建来源计划", "列出决定性、辅助、反方来源和缺口。"),
            _step(
                "获取和核验",
                "处理新材料并核对日期、定位和授权。",
                "AUTOMATED",
                "外部集成 / WealthData",
            ),
            _step("建证据结构", "区分事实、判断、推测、冲突、未知和反证。"),
            _step("形成解释与假设", "说明机制、驱动、催化因素和失效条件。"),
            _step(
                "交叉验证",
                "调用量化、财务、风险或外部资料验证。",
                "AUTOMATED",
                "研究 / WealthQuant / 风险",
            ),
            _step("形成结论", "回答原问题并标明置信、未知和使用边界。"),
            _step("审查与维护", "人工审核关键判断并设定复核触发。", "HUMAN_IN_LOOP", "Human"),
        ),
    ),
    "WA-WF-04": WorkflowTemplate(
        "量化研究",
        "用固定 Data、实验设计和可复现运行检验投资问题。",
        "WealthQuant / 实验与运行",
        (
            _step("固定假设", "说明经济机制、方向、范围和失败条件。"),
            _step(
                "定义 Data",
                "固定来源、字段、时点、样本和 Point-in-Time 规则。",
                "AUTOMATED",
                "WealthData",
            ),
            _step("设计实验", "预先确定特征、基准、指标、切分、成本和稳健性检查。"),
            _step(
                "实现与运行",
                "执行确定性程序并保存环境、参数、代码和 Data 快照。",
                "AUTOMATED",
                "WealthQuant",
            ),
            _step(
                "质量检查",
                "检查泄漏、偏差、过拟合、缺失、异常和口径变化。",
                "AUTOMATED",
                "WealthQuant / WealthData",
            ),
            _step(
                "评价结果", "比较样本内外、成本、容量、风险和替代解释。", "AUTOMATED", "WealthQuant"
            ),
            _step(
                "人工采用审查", "决定拒绝、补实验、纸面跟踪、采用或退役。", "HUMAN_IN_LOOP", "Human"
            ),
            _step("发布或关闭", "保存版本、监控条件、复核日或失败记录。"),
        ),
    ),
    "WA-WF-05": WorkflowTemplate(
        "机会形成",
        "把研究和量化结果整理成可审查的投资机会候选。",
        "决策 / 机会候选",
        (
            _step(
                "建立候选", "固定对象、机会来源、用途和截至时间。", "AUTOMATED", "核心服务 / 决策"
            ),
            _step("假设检查", "核对机制、催化因素、失效条件和复核触发。"),
            _step(
                "证据检查", "核对决定性证据、反证、冲突和新鲜度。", "AUTOMATED", "研究 / WealthData"
            ),
            _step(
                "量化检查", "核对运行版本、质量、适用范围或明确未覆盖。", "AUTOMATED", "WealthQuant"
            ),
            _step(
                "组合与风险检查", "识别政策、暴露、流动性和禁止事项。", "AUTOMATED", "组合 / 风险"
            ),
            _step("综合评估", "写清机会逻辑、最强反方、未知和限制。"),
            _step("人工复核", "决定进入决策、观察、补证据、退回或关闭。", "HUMAN_IN_LOOP", "Human"),
        ),
    ),
    "WA-WF-06": WorkflowTemplate(
        "投资决策",
        "冻结输入并汇总研究、量化、组合和风险，供 Human 作决定。",
        "决策 / 决策材料包与记录",
        (
            _step(
                "冻结决策快照",
                "固定对象、组合、政策、研究、量化、风险和截至时间。",
                "AUTOMATED",
                "决策",
            ),
            _step(
                "核对身份与有效性",
                "检查对象、口径、新鲜度与上游状态。",
                "AUTOMATED",
                "WealthData / 核心服务",
            ),
            _step("检查假设与证据", "核对核心逻辑、反方、冲突和未知。"),
            _step("检查量化", "核对运行质量、范围、限制或未覆盖。", "AUTOMATED", "WealthQuant"),
            _step(
                "检查组合与风险",
                "应用政策、仓位、集中度、流动性和硬风险。",
                "AUTOMATED",
                "组合 / 风险",
            ),
            _step("比较选项", "比较行动、等待、拒绝或退出及最强反方。"),
            _step("人工决定", "批准、拒绝、等待、补证据或无需行动。", "HUMAN_IN_LOOP", "Human"),
            _step(
                "保存与交接",
                "分开保存机会、材料包、决定和后续任务。",
                "AUTOMATED",
                "决策 / 核心服务",
            ),
        ),
    ),
    "WA-WF-07": WorkflowTemplate(
        "人工执行",
        "执行前检查、Human 券商端操作、事实记录与对账。",
        "决策 / 执行与对账记录",
        (
            _step("核对决定", "检查决定 ID、批准、有效期、条件和撤销状态。", "AUTOMATED", "决策"),
            _step(
                "执行前检查",
                "核对对象、方向、风险阻断、状态变化和禁止事项。",
                "AUTOMATED",
                "决策 / 组合 / 风险",
            ),
            _step(
                "人工执行或不执行", "Human 在券商端独立操作，或决定暂停、放弃。", "MANUAL", "Human"
            ),
            _step(
                "记录事实",
                "分开记录已执行、部分、未执行、失败或撤销。",
                "HUMAN_IN_LOOP",
                "Human + 决策",
            ),
            _step(
                "比较偏差",
                "比较计划与实际数量、价格、费用、时间和原因。",
                "AUTOMATED",
                "决策 / 组合",
            ),
            _step("对账", "与真实回单或账本核对并标记异常。", "HUMAN_IN_LOOP", "Human + 组合"),
            _step(
                "关闭与交接", "一致后进入监控，异常返回决策或风险处理。", "AUTOMATED", "核心服务"
            ),
        ),
    ),
    "WA-WF-08": WorkflowTemplate(
        "持续监控",
        "检查市场、组合、风险、假设、Data、模型和执行变化。",
        "对应业务模块 / 监控状态",
        (
            _step(
                "读取当前状态",
                "核对状态、上次复核、未完成事项和数据新鲜度。",
                "AUTOMATED",
                "核心服务 / 业务模块",
            ),
            _step(
                "检测变化",
                "检查市场、组合、风险、证据、Data、模型和执行。",
                "AUTOMATED",
                "WealthData / WealthQuant / 组合 / 风险",
            ),
            _step(
                "分类严重程度",
                "区分无变化、普通变化、需复核、警报和硬阻断。",
                "AUTOMATED",
                "规则引擎",
            ),
            _step(
                "先处理安全与硬风险",
                "冻结受影响动作并记录阈值、未知和最坏情形。",
                "AUTOMATED",
                "风险",
            ),
            _step("更新状态", "只写真实变化、到期、禁止动作和未知。", "AUTOMATED", "业务模块"),
            _step("路由任务", "为需要处理的问题选择一条下游工作流。", "AUTOMATED", "核心服务"),
            _step(
                "恢复与复核", "Human 批准例外或恢复，或设置下一复核日。", "HUMAN_IN_LOOP", "Human"
            ),
        ),
    ),
    "WA-WF-09": WorkflowTemplate(
        "复盘",
        "冻结当时信息，对账结果、归因错误并形成改进候选。",
        "复盘 / 结果与改进",
        (
            _step(
                "冻结当时信息",
                "找回原问题、来源、规则、Data、决定和执行版本。",
                "AUTOMATED",
                "复盘",
            ),
            _step("核对执行与结果", "分开计划、真实执行、结果、基准和观察窗口。"),
            _step(
                "比较预期与实际",
                "找出关键差异、发生时间和影响。",
                "AUTOMATED",
                "复盘 / WealthQuant",
            ),
            _step("归因", "区分研究、量化、市场、风险、执行、纪律和随机性。"),
            _step("评价决策质量", "在当时可得信息下评价过程。", "HUMAN_IN_LOOP", "Human"),
            _step("识别改进", "区分知识能力缺口、研究问题和系统问题。"),
            _step("人工确认与交接", "确认错误分类和是否发起后续任务。", "HUMAN_IN_LOOP", "Human"),
        ),
    ),
    "WA-WF-10": WorkflowTemplate(
        "学习与能力发展",
        "围绕真实任务补足能力缺口并验证迁移。",
        "外部集成 / Obsidian 学习与能力",
        (
            _step("定义能力缺口", "说明不会什么以及对真实任务的影响。"),
            _step("设定目标", "把目标写成可观察行为或产物。"),
            _step("选择材料", "选择主要来源并区分事实、方法、观点和未知。"),
            _step("理解与解释", "Human 用自己的话解释并回答反方问题。", "MANUAL", "Human"),
            _step("练习或实验", "Human 完成练习、复现、测验或小型实验。", "MANUAL", "Human"),
            _step("真实任务应用", "回到产生缺口的工作流中应用。", "MANUAL", "Human"),
            _step("人工复核", "判断能力是否迁移及仍有哪些限制。", "MANUAL", "Human"),
            _step("沉淀与交接", "保存可复用知识并交回原工作流。"),
        ),
    ),
    "WA-WF-11": WorkflowTemplate(
        "系统建设与改进",
        "受控修改规则、架构、字段、模板、Data、代码或平台。",
        "Git / 正式职责页与 CHANGELOG",
        (
            _step("定义系统问题", "记录现象、证据、当前版本、影响对象和目标。"),
            _step(
                "查重与现状核对",
                "读取入口、规则、目标文件、历史和当前 diff。",
                "AUTOMATED",
                "Codex / 核心服务",
            ),
            _step("设计方案", "明确范围、取舍、风险、迁移、验证和回滚。"),
            _step("判断批准要求", "区分可实施、事前批准和永久禁止。"),
            _step("实施", "在批准范围内修改并保留无关变化。", "AUTOMATED", "Codex / 开发工具"),
            _step(
                "验证", "执行链接、Schema、Data、代码、测试和回读检查。", "AUTOMATED", "Codex / CI"
            ),
            _step("发布或回滚", "更新正式位置、版本和 CHANGELOG，失败则回滚。"),
            _step("验收与关闭", "核对完成标准、限制、人工复核和下一步。"),
        ),
    ),
}


RUN_TRANSITIONS: dict[str, set[str]] = {
    "OPEN": {"IN_REVIEW", "WAITING_HUMAN", "BLOCKED", "CANCELLED"},
    "IN_REVIEW": {"WAITING_HUMAN", "BLOCKED", "COMPLETED", "CANCELLED"},
    "WAITING_HUMAN": {"IN_REVIEW", "BLOCKED", "CANCELLED"},
    "BLOCKED": {"IN_REVIEW", "CANCELLED"},
    "COMPLETED": set(),
    "CANCELLED": set(),
}


def get_workflow_catalog() -> list[WorkflowCatalogItemRead]:
    return [
        WorkflowCatalogItemRead(
            workflow_id=workflow_id,  # type: ignore[arg-type]
            name=template.name,
            purpose=template.purpose,
            default_result_location=template.result_location,
            steps=[
                WorkflowCatalogStepRead(
                    sequence=index,
                    title=step.title,
                    description=step.description,
                    execution_mode=step.execution_mode,  # type: ignore[arg-type]
                    planned_actor=step.planned_actor,
                )
                for index, step in enumerate(template.steps, start=1)
            ],
        )
        for workflow_id, template in WORKFLOW_TEMPLATES.items()
    ]


def create_workflow_run(db: Session, *, user_id: str, payload: WorkflowRunCreate) -> WorkflowRun:
    template = WORKFLOW_TEMPLATES[payload.workflow_id]
    run = WorkflowRun(
        run_number=_new_run_number(),
        owner_user_id=user_id,
        workflow_id=payload.workflow_id,
        workflow_name=template.name,
        object_type=payload.object_type,
        object_id=payload.object_id,
        object_title=payload.object_title,
        object_status=payload.object_status,
        execution_mode=payload.execution_mode,
        trigger_reason=payload.trigger_reason,
        expected_outcome=payload.expected_outcome,
        allowed_scope=payload.allowed_scope,
        completion_criteria=payload.completion_criteria,
        as_of=payload.as_of,
        source_ids=payload.source_ids,
        input_versions=payload.input_versions,
        unknowns=payload.unknowns,
        result_location=payload.result_location or template.result_location,
        next_action=payload.next_action,
        review_at=payload.review_at,
    )
    run.tasks = [
        WorkflowTask(
            sequence=index,
            title=step.title,
            description=step.description,
            execution_mode=step.execution_mode,
            planned_actor=step.planned_actor,
        )
        for index, step in enumerate(template.steps, start=1)
    ]
    db.add(run)
    db.flush()
    _audit(
        db,
        run=run,
        actor_id=user_id,
        action="workflow_run.created",
        message=f"已创建 {template.name} WorkflowRun。",
        details={"workflow_id": payload.workflow_id, "status": "OPEN"},
    )
    return run


def list_workflow_runs(
    db: Session,
    *,
    user_id: str,
    status: str | None = None,
    workflow_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[WorkflowRun]:
    query = select(WorkflowRun).where(WorkflowRun.owner_user_id == user_id)
    if status:
        query = query.where(WorkflowRun.status == status)
    if workflow_id:
        query = query.where(WorkflowRun.workflow_id == workflow_id)
    return list(
        db.scalars(query.order_by(WorkflowRun.updated_at.desc()).offset(offset).limit(limit))
    )


def get_workflow_run(db: Session, *, user_id: str, run_id: str) -> WorkflowRun | None:
    return db.scalar(
        select(WorkflowRun)
        .options(
            selectinload(WorkflowRun.tasks),
            selectinload(WorkflowRun.approvals),
            selectinload(WorkflowRun.audit_events),
        )
        .where(WorkflowRun.id == run_id, WorkflowRun.owner_user_id == user_id)
    )


def summarize_workflow_runs(db: Session, *, user_id: str) -> WorkflowRunSummaryRead:
    rows = db.execute(
        select(WorkflowRun.status, func.count(WorkflowRun.id))
        .where(WorkflowRun.owner_user_id == user_id)
        .group_by(WorkflowRun.status)
    ).all()
    counts = {status: count for status, count in rows}
    today = now_china().date()
    completed_today = (
        db.scalar(
            select(func.count(WorkflowRun.id)).where(
                WorkflowRun.owner_user_id == user_id,
                WorkflowRun.status == "COMPLETED",
                func.date(WorkflowRun.completed_at) == today.isoformat(),
            )
        )
        or 0
    )
    return WorkflowRunSummaryRead(
        total=sum(counts.values()),
        open=counts.get("OPEN", 0),
        in_review=counts.get("IN_REVIEW", 0),
        waiting_human=counts.get("WAITING_HUMAN", 0),
        blocked=counts.get("BLOCKED", 0),
        completed_today=completed_today,
    )


def update_workflow_run_status(
    db: Session,
    *,
    run: WorkflowRun,
    user_id: str,
    payload: WorkflowRunStatusUpdate,
) -> WorkflowRun:
    if payload.status == run.status:
        raise ValueError("WorkflowRun 已处于目标状态。")
    if payload.status not in RUN_TRANSITIONS[run.status]:
        raise ValueError(f"WorkflowRun 不能从 {run.status} 转为 {payload.status}。")
    if payload.status == "WAITING_HUMAN" and not payload.human_question:
        raise ValueError("进入 WAITING_HUMAN 时必须提供一个明确的人工确认问题。")
    if payload.status == "COMPLETED":
        incomplete_tasks = [task.title for task in run.tasks if task.status != "COMPLETED"]
        pending_approvals = [
            approval.question for approval in run.approvals if approval.decision == "PENDING"
        ]
        if incomplete_tasks:
            raise ValueError("完成前必须完成全部 WorkflowTask。")
        if pending_approvals:
            raise ValueError("完成前必须处理全部人工确认。")
        if (
            payload.result_write_status != "VERIFIED"
            or not payload.result_object_id
            or not payload.result_object_version
            or not payload.result_object_status
            or not payload.completion_evidence
        ):
            raise ValueError("完成前必须提供已回读结果的 ID、版本、状态和完成证明。")

    previous = run.status
    run.status = payload.status
    run.next_action = payload.next_action
    if payload.status == "IN_REVIEW" and run.started_at is None:
        run.started_at = now_china()
    if payload.status == "WAITING_HUMAN":
        run.approvals.append(
            WorkflowApproval(
                question=payload.human_question or "请确认下一步。",
                requested_by=user_id,
            )
        )
    if payload.status == "COMPLETED":
        run.result_object_id = payload.result_object_id
        run.result_object_version = payload.result_object_version
        run.result_object_status = payload.result_object_status
        run.result_write_status = payload.result_write_status or "VERIFIED"
        run.result_read_at = now_china()
        run.completed_at = now_china()
    elif payload.result_write_status is not None:
        run.result_write_status = payload.result_write_status

    _audit(
        db,
        run=run,
        actor_id=user_id,
        action="workflow_run.status_changed",
        message=f"WorkflowRun 状态已从 {previous} 更新为 {payload.status}。",
        details={"from": previous, "to": payload.status, "reason": payload.reason},
    )
    db.flush()
    return run


def update_workflow_task(
    db: Session,
    *,
    run: WorkflowRun,
    task_id: str,
    user_id: str,
    payload: WorkflowTaskUpdate,
) -> WorkflowTask:
    task = next((item for item in run.tasks if item.id == task_id), None)
    if task is None:
        raise LookupError("未找到该 WorkflowRun 的任务。")
    if payload.status == "COMPLETED" and not payload.completion_evidence:
        raise ValueError("完成任务时必须提供完成证明。")
    if payload.status == "BLOCKED" and not payload.error_message:
        raise ValueError("阻断任务时必须说明阻断原因。")

    previous = task.status
    task.status = payload.status
    task.actual_actor = payload.actual_actor
    task.completion_evidence = payload.completion_evidence
    task.output_refs = payload.output_refs
    task.error_message = payload.error_message
    run.next_action = payload.next_action
    if payload.status == "IN_PROGRESS" and task.started_at is None:
        task.started_at = now_china()
    if payload.status in {"COMPLETED", "CANCELLED"}:
        task.completed_at = now_china()
    _audit(
        db,
        run=run,
        task_id=task.id,
        actor_id=user_id,
        action="workflow_task.status_changed",
        message=f"任务“{task.title}”已从 {previous} 更新为 {payload.status}。",
        details={"from": previous, "to": payload.status},
    )
    db.flush()
    return task


def decide_workflow_approval(
    db: Session,
    *,
    run: WorkflowRun,
    approval_id: str,
    user_id: str,
    payload: WorkflowApprovalDecisionCreate,
) -> WorkflowApproval:
    approval = next((item for item in run.approvals if item.id == approval_id), None)
    if approval is None:
        raise LookupError("未找到该 WorkflowRun 的人工确认。")
    if approval.decision != "PENDING":
        raise ValueError("该人工确认已经处理。")
    approval.decision = payload.decision
    approval.decision_note = payload.decision_note
    approval.conditions = payload.conditions
    approval.approver_user_id = user_id
    approval.decided_at = now_china()
    run.status = "BLOCKED" if payload.decision == "REJECTED" else "IN_REVIEW"
    run.next_action = payload.next_action
    _audit(
        db,
        run=run,
        task_id=approval.task_id,
        actor_id=user_id,
        action="workflow_approval.decided",
        message=f"人工确认结果已记录为 {payload.decision}。",
        details={"approval_id": approval.id, "decision": payload.decision},
    )
    db.flush()
    return approval


def _new_run_number() -> str:
    return f"WR-{now_china():%Y%m%d}-{uuid4().hex[:8].upper()}"


def _audit(
    db: Session,
    *,
    run: WorkflowRun,
    actor_id: str,
    action: str,
    message: str,
    details: dict[str, object],
    task_id: str | None = None,
) -> None:
    db.add(
        WorkflowAuditEvent(
            workflow_run_id=run.id,
            task_id=task_id,
            actor_type="HUMAN",
            actor_id=actor_id,
            action=action,
            message=message,
            details=details,
        )
    )
