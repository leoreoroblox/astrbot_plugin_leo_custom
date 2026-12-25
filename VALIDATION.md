# 2.1.0 验证记录

日期：2026-12-25。执行环境：Windows、Python 3.12.8、Node.js。

## 已验证

- 6 个 Python 源文件通过 Python 3.10 语法规则解析和内存编译，不生成字节码文件；前端 JavaScript 通过 Node 语法检查。
- 主程序有 168 个连续编号且名称不重复的功能目录条目，分为 12 类；FEATURES.md 从同一份目录生成，群内及面板目录使用实际长度。
- 后台 JSON 设置表单 42 项，可解析；所有密钥、主人密码与外部服务网址默认留空。三个视图标题 JSON 可解析。
- 43 项 Python 离线行为测试通过，新增覆盖待办所有权、每日打卡幂等性和连续天数、书签隔离、提案评审、活动名额与重复报名、商城扣积分扣库存、核销及退款防重、规则快照、批量积分先校验、案件群隔离、维护发布、环境变量密钥及面板敏感字段排除。
- 10 项 JavaScript 离线 DOM/Bridge 测试通过，覆盖目录筛选、切群、开关、未授权与无宿主状态、文本注入隔离、草稿预览不写入、发布确认、绝对时间输入、手机预览、工作台提交及兑换退款确认。测试中的 100 条模拟目录用于验证渲染，与生产目录数量无关。
- 工作目录与插件的忽略规则涵盖 QQ API 参考文件、原有三张截图及新增 UI 参考图目录；原件保留在原路径，没有修改或删除。未加入真实凭据、真实群号或外部脚本。

复现命令（从插件根目录执行）：

```text
python -B tests/check_sources.py
python -B tests/run_offline.py
node --check views/leo-custom/app.js
node --test tests/dashboard.test.cjs
```

重新生成功能说明：`python -B tests/build_feature_docs.py`。

## 验证限制

本机标准 unittest 的非同步事件回圈在 socketpair 初始化阶段阻塞，故使用 `python -B tests/run_offline.py` 执行完全 mock、不得挂起的测试 coroutine。GitHub CI 仍使用标准 unittest，配置 Python 3.10／3.12 与 Node 22 检查；本次没有执行远端 GitHub CI。

未启动真实 AstrBot v4.30.5 或真实浏览器进行整合／排版验收，未连接 OneBot、Supabase、AI、Roblox 或桥接服务验证真实请求。QQ 官方适配器的管理接口尚未接入。请部署后先在测试群验收视图入口、账号授权、入群、撤回、禁言、通知及外部服务。

**700 项目标未完成**；当前 168 条目录不能解释为已达到 350 项管理员功能及 350 项互动功能。
