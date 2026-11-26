# WealthOS 研究项目代表性样本

类型：产品证据与测试 fixture
状态：当前参考 fixture
最后核验：2026-08-11
计划引用更新：2026-09-12
权威范围：研究项目、外部材料引用、正反证据、假设版本和人工确认结论的合成验收输入

## 交付结论

[样本目录](../../apps/api/tests/fixtures/wealth_os/research_project/README.md)提供一套完全合成、
无个人信息、`CC0-1.0` 的研究项目图谱：

- 一个以合成证券为主对象的公司研究项目，保留研究问题、范围、`as_of` 和独立人工决策边界。
- 两个 Zotero 引用只保存条目/附件 key、书目元数据、稳定 URI、页码、hash 和健康状态，
  不复制原文或附件。
- 两个 Obsidian 链接只保存合成 vault 引用、相对路径、URI、heading、block ID、hash 和健康状态，
  不保存真实 vault、绝对路径或笔记正文。
- 五条证据精确覆盖三条支持和两条反对，逐条保留强度、可信度、`effective_at`、`known_at`、
  材料引用和来源定位。
- 同一假设的三个连续版本记录从双位数增长前提，到中个位数条件，再到具备明确验证标准和反证条件的
  已批准条件式假设；每次变化均回链触发证据和变更说明。
- 研究结论同时引用全部正反证据、四个材料引用和当前假设版本，保留适用范围、失效条件和人工确认，
  但明确不自动创建投资决定或组合事实。

一个 Obsidian 链接故意为 `stale`，相关证据标为 `source_stale`，同时继续保留到假设和结论的关系，
用于验收连接失效时的降级行为。`expected-traceability.json` 固定计数、当前假设、结论追溯路径和降级期望；
`fixture-manifest.json` 固定文件集合、SHA-256、许可、脱敏和外部全文边界。

## 当前实现边界

本制品冻结 `REFERENCE_OS_P03` 参考 fixture 和验收语义，固定标记保留历史含义。P07-S01 已接入
本人 `ResearchProject` 和 `ResearchReference`，支持人工登记 Zotero/Obsidian 的定位和可得时间。
P07-S02 已接入人工证据与假设版本，沿用引用可得时间和目前的来源状态。P07-S03 已接入可复核的结论版本和人工事件候选，外部连接按后续轮次接入。[研究结论与事件候选](wealth-os-research-synthesis.md) · [证据与假设](wealth-os-research-judgments.md) · [研究项目与材料引用](wealth-os-research-projects.md)

正式事实所有权、状态转换、旧研究对象兼容映射、研究项目体验，以及
Zotero/Obsidian 只读连接、健康检查和失效恢复统一按[开发计划](wealth-os-development-plan.md)的研究轮次实施。本样本不会连接或改写真实外部库。

## 验证

```bash
python3 scripts/verify_wealth_os_research_project_fixture.py
uv run --project apps/api pytest -q --noconftest \
  apps/api/tests/test_research_project_fixture.py
```

校验器验证稳定 hash、脱敏、外部正文禁集、URI/locator、引用完整性、证据方向与双时间、假设版本链、
结论人工确认和决策边界。九项定向测试覆盖只读重复验证、hash 漂移、语义篡改、外部引用边界、正反证据、
版本变化、当时可知时间、连接降级和结论不自动变成决定。
