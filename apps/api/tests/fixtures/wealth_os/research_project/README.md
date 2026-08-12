# 研究项目代表性样本

本目录是 `fixture-research-project-v1` 的完全合成研究项目 fixture，按 `CC0-1.0` 使用，
不含真实个人信息、投资建议、Zotero 正文、附件内容或 Obsidian 笔记正文。

样本以一个合成证券为主对象，沿着“项目—材料引用—正反证据—假设版本—人工确认结论”
形成可追溯链：

- `materials/zotero-items.json` 只保存条目/附件稳定 key、书目元数据、页码定位、hash 和健康状态；
  不复制原文或附件。
- `materials/obsidian-links.json` 只保存合成 vault 引用、相对路径、URI、标题、heading、block ID、
  hash 和健康状态；不保存绝对本地路径或笔记正文。
- `evidence.json` 同时包含支持与反对方向，并保留强度、可信度、双时间和精确来源定位。
- `hypothesis-history.json` 固定三个版本：反方证据先推翻双位数增长前提，再将假设收窄为具有
  明确验证与反证条件的条件式盈利韧性判断。
- `conclusion.json` 同时引用正反证据、当前假设版本和四个材料引用；结论由合成人工身份确认，
  但不会自动创建投资决定或组合事实。
- `activity.json` 和 `expected-traceability.json` 固定事件顺序与机器可验证的追溯路径。

`material-obsidian-002` 故意标记为 `stale`，用于证明外部连接或链接暂时失效时，WealthOS
仍保留材料引用、证据、假设和结论关系。样本不会连接或改写真实 Zotero/Obsidian 库。

校验命令：

```bash
python3 scripts/verify_wealth_os_research_project_fixture.py
```
