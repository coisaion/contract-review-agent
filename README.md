# 契约镜：合同审阅与审批 Agent V3.1

**语言：** 简体中文 | [English](README.en.md)

[README](README.md) · [Contributing](CONTRIBUTING.md) · [MIT License](LICENSE)

面向企业合同审阅场景的本地 Web 应用。系统完成合同解析、扫描件 OCR、字段抽取、规则检查、风险定位、法务指派、多级人工审批、版本对比、报告导出和完整审计。

系统只提供辅助审阅，不替代律师，不自动批准合同，不自动修改或覆盖原始文件。

## V3.1 已实现范围

- PDF、DOCX 文本解析与页码、条款定位。
- 扫描 PDF 自动 OCR，记录页级置信度和低置信度提示。
- NDA、采购合同、服务合同三类合同。
- 合同类型、合同方、金额、日期、付款周期、自动续约、通知期、责任上限、适用法律等字段抽取。
- NDA 8 条、采购合同 9 条、服务合同 9 条可配置规则。
- 风险严重级别、原文引用、页码、解释、修改建议和审批角色。
- 真实账号密码登录，scrypt 密码哈希、数据库会话和 HttpOnly Cookie。
- 五种角色：提交人、法务、法务主管、财务、管理员。
- 服务端权限校验；提交人不能审批自己的合同。
- 法务指派、审批截止时间、多级审批、退回后重新提交。
- 站内通知、已读状态和法务主管/管理员催办。
- 修订版本重新审阅和风险处置继承。
- 审阅报告、修订备忘录 PDF/DOCX 导出。
- 异步处理任务、处理进度、失败原因、手动重试。
- Redis/RQ 队列模式、线程回退模式、内联测试模式。
- Alembic V3 迁移和 V1 SQLite 导入脚本。
- 规则集草稿、历史合同模拟、发布、归档和不可变发布版本。
- 201 份脱敏评测样例及字段、风险精确率、召回率、F1 回归。
- MinerU 风格前端、持久化亮暗主题切换和 GitHub 仓库入口。
- 审批期间禁止换版；最终批准或拒绝后的风险处置冻结。
- 损坏文件自动清理，上传大小在执行解析前限制。
- 后台处理状态自动轮询，无需手动刷新。
- OIDC Authorization Code + PKCE 和 SAML SP 登录接入点，支持企业角色声明映射。
- 数据库持久化登录限流、强密码策略、密码重置令牌、CSRF 防护和设备会话撤销。
- 生产环境强制 Secure Cookie，并校验 `APP_SECRET`、指标访问凭据、调试重置令牌开关和运行时建表开关。
- 合同列表服务端分页、状态/风险/相对方/金额筛选和 PostgreSQL 全文检索。
- 管理端审批模板配置、同角色转交、超时提醒与自动升级。
- SSE 实时通知流和 Nginx 流式代理配置。
- HTTP、任务、OCR、规则命中、队列和待审批指标的 Prometheus 文本端点及告警规则。
- 合法授权真实脱敏合同的 manifest 导入、PII 扫描和分合同类型评测。

## 架构

```text
React + Vite
      |
      v
FastAPI API
      |
      v
Authentication + Permission Guard
      |
      v
Application Services
  Contract / Approval / Notification / Report / RuleSet
      |
      v
Workflow + Task Queue
  ReviewAgent / ProcessingJob / Redis RQ
      |
      +--> PDF + DOCX parsers
      +--> RapidOCR
      +--> extraction + evidence retrieval
      +--> versioned rules + comparison
      +--> report generation
      |
      v
PostgreSQL 16 / SQLite
Redis
Local File Storage
```

后端模块：

- `backend/app/auth/`：密码、会话、登录限流和权限判断。
- `backend/app/api/`：认证、合同、审批、通知、规则集、审计和评测接口。
- `backend/app/application/`：合同、审批、通知、报告和规则集服务。
- `backend/app/tasks/`：异步任务和 RQ/线程执行器。
- `backend/app/parsers/`：PDF、DOCX 和 OCR。
- `backend/app/retrieval/`：字段抽取与证据定位。
- `backend/app/rules/`：默认规则和确定性检查器。
- `backend/app/services/`：初始化数据、规则集版本和离线评测。
- `backend/migrations/`：Alembic 迁移。
- `backend/evaluation/`：基线、201 份脱敏样例和回归阈值。
- `deploy/`：Prometheus 抓取配置和合同审阅告警规则。

## 本地启动

在仓库根目录安装依赖：

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt -r backend\requirements-dev.txt

cd frontend
npm ci
npm run build
cd ..
```

启动 API 并由 FastAPI 托管前端构建：

```powershell
$env:PYTHONPATH = "backend"
$env:TASK_MODE = "inline"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

打开 [http://127.0.0.1:8000](http://127.0.0.1:8000)。API 文档位于 [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)。

本地默认数据库为 `data/contract_review_v2.db`，原始文件保存在 `data/uploads/`，导出文件保存在 `data/exports/`。

### 前后端分离开发

终端 1：

```powershell
$env:PYTHONPATH = "backend"
$env:TASK_MODE = "thread"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

终端 2：

```powershell
cd frontend
npm run dev
```

打开 [http://127.0.0.1:5173](http://127.0.0.1:5173)。

## 演示账号

所有演示账号密码均为 `Demo123!`。演示账号和示例合同只在非生产环境创建，生产环境不会自动创建这些账号。

`Demo123!` 仅用于本地演示登录。修改密码和密码重置执行 12 位强密码策略，并要求大小写、数字、特殊字符，且不能包含邮箱前缀或姓名。

| 角色 | 邮箱 | 能力 |
| --- | --- | --- |
| 提交人 | `submitter@example.local` | 上传、查看自己的合同、修订、提交审批 |
| 法务 | `legal@example.local` | 查看指派合同、风险处置、法务审批 |
| 法务主管 | `lead@example.local` | 指派法务、催办、最终审批、查看全局审计 |
| 财务 | `finance@example.local` | 处理高金额合同的财务审批节点 |
| 管理员 | `admin@example.local` | 全部合同、规则治理、审计、离线评测 |

## 多级审批规则

默认审批路由是确定性的：

- 普通合同：法务审批。
- 高风险合同：法务 → 法务主管。
- 采购或服务合同金额不低于 50 万：法务 → 财务 → 法务主管。

审批步骤检查当前角色、指派人、步骤状态和合同提交人，不能通过修改前端绕过。

管理员可在“审批流程”页面通过条件卡片和可视化审批步骤维护模板，不需要编辑 JSON。模板按合同类型、风险和金额条件匹配，审批人组包括法务、财务和法务主管；可指定具体审批人、处理时限和超时升级人。保存前可以用历史合同运行匹配测试，确认是否会命中或被更高优先级模板覆盖。

审批人可以将当前步骤转交给同角色组内的有效用户。系统记录转交来源、写入通知和审计事件。超过截止时间的待审批步骤会由调度器提醒并升级给法务主管；调度器使用通知去重键保证重复扫描不会重复生成同一通知。

## 企业身份与安全

本地默认仍保留账号密码登录，便于离线演示。企业环境可启用 OIDC 或 SAML：

```text
OIDC_ENABLED=true
OIDC_ISSUER=https://idp.example.com
OIDC_CLIENT_ID=contract-review
OIDC_CLIENT_SECRET=...
OIDC_REDIRECT_URL=https://contract-review.example.com/api/auth/sso/oidc/callback
OIDC_ROLE_CLAIM=roles
OIDC_ROLE_MAPPING={"legal_group":"legal","lead_group":"legal_lead"}
```

OIDC 使用 Authorization Code + PKCE，校验 issuer、audience、JWT 签名、过期时间和 nonce。SAML SP 元数据位于：

```text
GET /api/auth/sso/saml/metadata
```

SAML 相关环境变量包括 `SAML_IDP_ENTITY_ID`、`SAML_IDP_SSO_URL`、`SAML_IDP_X509_CERT` 和 ACS 地址 `SAML_ACS_URL`。

安全边界：

- 登录失败记录存入数据库，按“账户 + IP”在配置窗口内限流。
- 所有需要身份且会修改数据的接口校验 `X-CSRF-Token`；SSO 回调使用 state/RelayState 防护。
- Session Cookie 为 HttpOnly，CSRF Cookie 由前端读取后放入请求头。
- 生产环境自动启用 Secure Cookie；`ENVIRONMENT=production` 时启动会拒绝默认 `APP_SECRET`，同时要求 `AUTO_CREATE_SCHEMA=false` 和 `PASSWORD_RESET_EXPOSE_TOKEN=false`。
- “登录设备”页面可以查看活动会话并撤销当前设备、其他设备或全部会话。
- 密码重置支持 SMTP 投递。开发环境默认返回一次性重置令牌；生产环境关闭调试令牌后，必须配置 `SMTP_HOST`、`SMTP_FROM` 等参数，或显式设置 `PASSWORD_RESET_ENABLED=false`。

## 合同检索与分页

合同总览使用服务端分页接口，避免一次性把所有合同和全文传到浏览器：

```text
GET /api/contracts/search?page=1&page_size=20&q=保密&status=PENDING_REVIEW
    &contract_type=NDA&risk_level=HIGH&counterparty=远山
    &amount_min=100000&amount_max=1000000
```

PostgreSQL 使用 `to_tsvector('simple', search_text)` 的 GIN 索引；中文子串关键词同时保留 `ILIKE` 回退，防止分词器把连续中文视为单一 token。`/api/contracts/summary` 返回分页表以外的总数、状态计数、风险计数和侧边栏队列数。

## 实时通知

`GET /api/notifications/stream` 返回 SSE 事件流，连接建立后推送最新通知、未读数和心跳。前端使用 `EventSource` 自动重连；Nginx 为该路径关闭代理缓冲并延长读取超时。

SSE 当前使用每 4 秒一次的数据库轮询。单机 MVP 足够可靠；多实例部署如需更低延迟和更低数据库压力，可替换为 Redis Pub/Sub 或消息总线，但 API 契约不变。

## 可观测性

启用指标后可访问：

```text
GET /api/metrics
Authorization: Bearer <METRICS_TOKEN>
```

指标包括：

- HTTP 请求总数和耗时。
- 合同处理任务成功/失败数和耗时。
- OCR 文档时长、超时次数和 worker 错误。
- 规则命中数。
- 处理队列长度与待审批步骤数。

Prometheus 配置位于 `deploy/prometheus.yml`，告警规则位于 `deploy/alert-rules.yml`。Docker Compose 内置 Prometheus，默认地址为 [http://127.0.0.1:9090](http://127.0.0.1:9090)。

生产环境启用指标时必须配置 `METRICS_TOKEN`，否则应用拒绝启动。

## 风险继承

上传修订版本后会重新执行 OCR、字段抽取和规则检查。若同一规则再次命中，并且原文证据规范化和相似度达到阈值，则继承上一版本的：

- 风险状态。
- 处置说明。
- 处置人。
- 来源风险和来源版本。

如果风险证据发生实质变化，新风险重新回到待处理状态。

## OCR

PDF 默认先使用 PyMuPDF 提取文字。低文字量页面自动渲染为图像并调用 RapidOCR。系统记录：

- 解析模式：`PDF_TEXT`、`PDF_MIXED`、`PDF_OCR`。
- OCR 页数。
- 平均 OCR 置信度。
- 页级 OCR 标记和低置信度标记。
- OCR 失败与解析告警。

OCR 可通过以下环境变量控制：

```text
OCR_ENABLED=true
OCR_MIN_CHARS_PER_PAGE=20
OCR_TIMEOUT_SECONDS=180
OCR_WORKER_CONCURRENCY=1
```

OCR 按文档启动受控子进程，同一 worker 只加载一次模型并批量处理该文档需要 OCR 的页面。`OCR_TIMEOUT_SECONDS` 与整任务 `TASK_TIMEOUT_SECONDS` 同时生效，超时会强制终止 worker；全局 worker 并发默认值为 1。

## 异步任务

`TASK_MODE` 支持：

- `inline`：请求内同步完成，适合测试。
- `thread`：本地后台线程执行，适合单机演示。
- `redis`：通过 Redis + RQ 执行，适合 Docker Compose 和多进程部署。

`TASK_DELAY_SECONDS` 默认为 `0`，仅用于演示和自动化测试中稳定观察异步状态。

上传接口先创建合同、版本和 `ProcessingJob`，再排队处理。失败任务保留原文件、错误原因和重试次数，可以从合同页面手动重试。

API 会定期扫描超过 `TASK_REQUEUE_AFTER_SECONDS` 仍停留在
`QUEUED/PARSING/EXTRACTING/OCR/CHECKING` 的任务，原子认领后重新入队。
Redis 队列启用 AOF 持久化，降低重启导致消息丢失的风险。

## Docker Compose

```powershell
docker compose up --build
```

打开 [http://127.0.0.1:8080](http://127.0.0.1:8080)。

Compose 包含：

- PostgreSQL 16 主数据库。
- Redis 7 队列。
- Redis AOF 持久化卷。
- FastAPI API。
- RQ Worker。
- Nginx 托管前端并反向代理 `/api`。
- Prometheus 指标采集与合同审阅告警规则。
- PostgreSQL 与合同文件持久化卷。

API 容器启动时先执行 `alembic upgrade head`。

## 数据库迁移

本地 SQLite 数据库：

```powershell
cd backend
$env:PYTHONPATH = "."
..\.venv\Scripts\alembic.exe upgrade head
```

迁移配置会把相对 SQLite 路径解析到仓库根目录的 `data/`，因此无论从仓库根目录还是 `backend/` 启动迁移，都会操作应用实际使用的数据库。开发环境可通过 `AUTO_CREATE_SCHEMA=true` 快速建表；生产环境必须关闭该选项并只使用 Alembic。

新数据库：

```powershell
cd backend
$env:DATABASE_URL = "postgresql+psycopg://contract_review:contract_review@localhost:5432/contract_review"
..\.venv\Scripts\alembic.exe upgrade head
```

生产数据库迁移后，在仓库根目录创建首个管理员、默认审批模板和根规则集：

```powershell
$env:PYTHONPATH = "backend"
$env:BOOTSTRAP_ADMIN_EMAIL = "admin@company.example"
$env:BOOTSTRAP_ADMIN_NAME = "企业管理员"
$env:BOOTSTRAP_ADMIN_PASSWORD = "<至少 12 位的强密码>"
.\.venv\Scripts\python.exe -m scripts.bootstrap_production
```

该命令可重复执行：已有有效管理员时会复用，不会创建演示用户或示例合同。

V1 SQLite 导入到新的 V3 PostgreSQL 数据库，在仓库根目录执行：

```powershell
$env:PYTHONPATH = "backend"
$env:DATABASE_URL = "postgresql+psycopg://contract_review:contract_review@localhost:5432/contract_review"
.\.venv\Scripts\python.exe -m scripts.import_v1_sqlite .\data\contract_review.db
```

导入脚本会创建 V3 表、复制用户/规则/合同/版本/风险/审批/审计记录，并为演示用户建立可登录凭据。目标数据库必须为空，防止覆盖已有数据。

## 审阅报告与修订备忘录

合同详情页可导出：

- 审阅报告 PDF。
- 审阅报告 DOCX。
- 修订备忘录 PDF。
- 修订备忘录 DOCX。

审阅报告包含字段、风险原文、页码、修改建议、风险处置和人工审批记录。修订备忘录包含字段、条款和风险变化。每次导出都会写入审计日志。

## 规则集版本化

规则集按合同类型维护：

- `DRAFT`：草稿。
- `TESTING`：已完成模拟，可发布。
- `PUBLISHED`：生产版本，不可直接修改。
- `ARCHIVED`：历史发布快照。

发布前必须有历史合同模拟记录。合同版本保存执行时的 `rule_set_version_id`，因此后续规则变更不会篡改历史审阅结果。

## 离线评测

内置数据集：

- `backend/evaluation/baseline.json`：4 个快速基线案例。
- `backend/evaluation/pilot-redacted-200.json`：201 个 NDA、采购、服务脱敏样例。

在仓库根目录运行：

```powershell
$env:PYTHONPATH = "backend"
$env:DATABASE_URL = "sqlite:///./backend/data/evaluation.db"
.\.venv\Scripts\python.exe -m scripts.run_evaluation
```

Web 管理员的“离线评测”页面默认运行 201 份样例。指标包括：

- 字段准确率。
- 风险精确率、召回率、F1。
- 案例完全命中率。
- 严重级别准确率。
- 条款/证据定位准确率。
- 误报率、真负例和分合同类型指标。
- 回归阈值检查和 CI 退出码。

### 合法授权的真实脱敏合同

201 份内置样例是**合成脱敏回归数据**，不是客户真实合同，也不能证明真实合同上的泛化能力。真实语料必须先取得合法授权并完成脱敏复核，再通过 manifest 导入：

```powershell
cd backend
$env:PYTHONPATH = "."
..\.venv\Scripts\python.exe -m scripts.import_real_evaluation .\evaluation\real-redacted\manifest.json
..\.venv\Scripts\python.exe -m scripts.validate_real_evaluation .\evaluation\real-redacted-approved.json
```

格式示例和操作要求见 `backend/evaluation/real-redacted/README.md`。导入脚本检查授权编号、授权确认、脱敏确认、案例数量、字段/风险标注，并拒绝手机号、身份证号、银行卡号、税号、个人邮箱等明显未脱敏内容。生成的真实语料文件默认被 `.gitignore` 排除。

## 测试

后端测试，在仓库根目录执行：

```powershell
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -m pytest backend\tests -q --basetemp=.pytest-tmp
```

当前后端回归为 58 个测试，覆盖登录限流持久化、强密码、密码重置与统一响应、SMTP 后台投递、CSRF、生产配置边界、生产首次管理员初始化、演示数据边界、生产 Secure Cookie、设备会话、SSE 会话失效、OIDC PKCE、SAML 默认角色、用户目录最小化、Header 指标鉴权、冻结迁移基线、服务端分页/全文检索、审批模板可视化配置与匹配预览、法务审批转交可见性、超时升级、风险处置权限、陈旧队列重投、入队失败恢复、真实语料导入与脱敏校验、异步处理、OCR、多级审批、风险继承、报告、规则集和 201 例合成回归。

前端构建：

```powershell
cd frontend
npm run build
```

浏览器冒烟：

```powershell
cd frontend
$env:APP_URL = "http://127.0.0.1:3344"
npm run smoke:ui
```

验证登录、SSE 通知、合同审阅、服务端分页、设备会话、报告下载、多级审批、审批模板、规则治理、离线评测、移动端布局、横向溢出和浏览器运行错误。截图输出到 `screenshots/`。

## 关键假设与边界

1. 本地开发默认 SQLite，正式部署使用 PostgreSQL 16。SQLite 只用于测试和单机演示。
2. OpenAI 或其他外部大模型未接入。字段抽取和风险规则是可解释的确定性实现，便于离线运行和回归。
3. RapidOCR 使用本地模型，不把合同文件上传第三方服务。
4. 当前评测集包含 201 个脱敏法律文本样例，组织和标识均为合成数据；仓库中没有客户真实合同。
5. 规则是 V3 试点基线，不构成法律意见。企业法务应确认本地规则、金额阈值和审批路由。
6. OIDC 与 SAML 代码路径已实现，但仓库没有配置真实企业 IdP、证书轮换、账户离职同步或 SCIM。上线前必须在目标 IdP 沙箱完成联调。
7. 密码重置令牌已经持久化并支持一次性使用；生产可通过 SMTP 投递重置链接，也可显式关闭密码重置。
8. 登录限流已持久化到数据库，适合单体和多进程共享同一数据库的部署；更高吞吐的网关级限流仍建议由 WAF/API Gateway 承担。
9. 审批超时调度器使用数据库行锁和 `SKIP LOCKED`；生产多实例仍建议单独部署调度器。
10. SSE 通知当前使用数据库短轮询，适合 MVP；更高并发场景应替换为 Redis Pub/Sub 或事件总线。
11. 真实脱敏评测管线只提供导入、校验和执行框架。仓库不附带真实合同，必须由数据所有权方提供合法授权语料。
12. 文件本地保存，生产应迁移到 MinIO/S3，并增加恶意文件扫描、加密和保留策略。
13. 审计记录当前可查询、不可在业务界面修改，但未实现外部 WORM 存储或区块链式防篡改。
14. 第一版不包含 Word 插件、电子签章、自动法律结论、自动批准、自动覆盖原合同、多租户、Kubernetes 或 pgvector。
15. 生产环境不会播种演示用户、示例合同或默认审批模板。首次部署必须通过受控初始化流程创建管理员、业务用户和审批模板，否则提交审批会明确返回“未配置审批模板”。

## 目录速览

```text
backend/
  app/
    api/ application/ auth/ parsers/ retrieval/ rules/ services/ tasks/ tools/ workflow/
  evaluation/
    real-redacted/
  migrations/
  scripts/
  tests/
frontend/
  scripts/smoke-ui.mjs
  src/components/
  src/lib/
docker-compose.yml
deploy/
README.md
README.en.md
```

## Contributing

开发环境、测试命令、PR 检查和安全数据要求见 [CONTRIBUTING.md](CONTRIBUTING.md)。

## License

本项目使用 [MIT License](LICENSE)。
