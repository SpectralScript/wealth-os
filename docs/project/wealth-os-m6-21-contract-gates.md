# M6.21：修复契约门禁

状态：`COMPLETE`
日期：2026-08-20
适用工程：WealthOS

## 结论

前端 API 契约门禁已经从“字符串前缀存在”升级为“完整模板路径和 HTTP 方法精确匹配”。运行时
OpenAPI、固定 manifest、生成 TypeScript schema 与实际前端调用现在形成连续门禁，不能再用路径族前缀、
模板截断、错误方法或动态不可审计路径绕过。

## 已修复的漏检

- 旧 `_matches_openapi` 会把未发布的 `/api/v1/data` 视为已发布，因为其下存在子路由；现改为路径段数、
  静态段和参数段完全匹配。
- 旧正则在模板字符串第一个 `${...}` 处停止，无法检查动态参数后的 `/apply`、`/reject` 等后缀；
  现解析完整 TypeScript 模板字符串，将路径参数规范化后再比较。
- 旧门禁只比较路径，不比较 GET/POST/PUT/PATCH/DELETE；现从公共 helper、`this.request` 和直接
  `fetch` 调用提取方法并与对应 OpenAPI operation 比较。
- helper 或 Data Platform request 若使用运行时变量拼装路径，现在失败关闭，必须使用可静态审计的
  完整 `/api/v1/*` 模板。

Data Platform 客户端已删除 `DATA_PLATFORM_API_PREFIX`、`QUANT_RUNTIME_API_PREFIX` 与 `apiPrefix`
拼装，来源控制/标准数据调用全部改用完整路径；底层 request 只负责基址、查询参数和传输。

## 门禁闭环

1. API 测试用运行时 FastAPI OpenAPI 校验 `openapi-schema-manifest.json`。
2. API 测试校验 `openapi.generated.ts` 与运行时 schemas 完全一致。
3. `verify_wealth_os_frontend_api_contract.py` 精确校验全部生产 TypeScript API 路径模板和 HTTP 方法。
4. `test_frontend_api_contract.sh` 证明错误模板后缀、错误方法、动态路径和仅前缀命中均会失败。
5. `verify_wealth_os_m6_21_contract_gates.py` 固定上述实现和 CI 接线，全部进入 required policy/API/Web
   门禁。

## 边界

本阶段没有改变 API schema、业务行为或数据库结构，也没有生成兼容路由。它只修复门禁的漏报，
并把 Data Platform 前端路径改为语义等价的完整路径。没有触碰 staging/production、远端发布或数据。
