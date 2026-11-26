# 契约镜：合同审阅与审批 Agent V2

面向企业合同审阅场景的本地 Web 应用。系统完成合同解析、扫描件 OCR、字段抽取、规则检查、风险定位、法务指派、多级人工审批、版本对比、报告导出和完整审计。

系统只提供辅助审阅，不替代律师，不自动批准合同，不自动修改或覆盖原始文件。

## V2 已实现范围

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
- Alembic V2 迁移和 V1 SQLite 导入脚本。
- 规则集草稿、历史合同模拟、发布、归档和不可变发布版本。
- 60 份脱敏评测样例及字段、风险精确率、召回率、F1 回归。
- MinerU 风格前端、持久化亮暗主题切换和 GitHub 仓库入口。
- 审批期间禁止换版；最终批准或拒绝后的风险处置冻结。
- 损坏文件自动清理，上传大小在执行解析前限制。
- 后台处理状态自动轮询，无需手动刷新。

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
- `backend/evaluation/`：基线、60 份脱敏样例和回归阈值。

## 本地启动

安装依赖：

```powershell
cd C:\Users\coisaion\Desktop\hetong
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

所有演示账号密码均为 `Demo123!`。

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
```

## 异步任务

`TASK_MODE` 支持：

- `inline`：请求内同步完成，适合测试。
- `thread`：本地后台线程执行，适合单机演示。
- `redis`：通过 Redis + RQ 执行，适合 Docker Compose 和多进程部署。

`TASK_DELAY_SECONDS` 默认为 `0`，仅用于演示和自动化测试中稳定观察异步状态。

上传接口先创建合同、版本和 `ProcessingJob`，再排队处理。失败任务保留原文件、错误原因和重试次数，可以从合同页面手动重试。

## Docker Compose

```powershell
docker compose up --build
```

打开 [http://127.0.0.1:8080](http://127.0.0.1:8080)。

Compose 包含：

- PostgreSQL 16 主数据库。
- Redis 7 队列。
- FastAPI API。
- RQ Worker。
- Nginx 托管前端并反向代理 `/api`。
- PostgreSQL 与合同文件持久化卷。

API 容器启动时先执行 `alembic upgrade head`。

## 数据库迁移

新数据库：

```powershell
cd backend
$env:DATABASE_URL = "postgresql+psycopg://contract_review:contract_review@localhost:5432/contract_review"
..\.venv\Scripts\alembic.exe upgrade head
```

V1 SQLite 导入到新的 V2 PostgreSQL 数据库：

```powershell
cd C:\Users\coisaion\Desktop\hetong
$env:PYTHONPATH = "backend"
$env:DATABASE_URL = "postgresql+psycopg://contract_review:contract_review@localhost:5432/contract_review"
.\.venv\Scripts\python.exe -m scripts.import_v1_sqlite .\data\contract_review.db
```

导入脚本会创建 V2 表、复制用户/规则/合同/版本/风险/审批/审计记录，并为演示用户建立可登录凭据。目标数据库必须为空，防止覆盖已有数据。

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
- `backend/evaluation/pilot-redacted-60.json`：60 个 NDA、采购、服务脱敏样例。

运行：

```powershell
cd C:\Users\coisaion\Desktop\hetong
$env:PYTHONPATH = "backend"
$env:DATABASE_URL = "sqlite:///./backend/data/evaluation.db"
.\.venv\Scripts\python.exe -m scripts.run_evaluation
```

Web 管理员的“离线评测”页面默认运行 60 份样例。指标包括：

- 字段准确率。
- 风险精确率、召回率、F1。
- 案例完全命中率。
- 严重级别准确率。
- 回归阈值检查和 CI 退出码。

## 测试

后端：

```powershell
cd C:\Users\coisaion\Desktop\hetong
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -m pytest backend\tests -q --basetemp=.pytest-tmp
```

覆盖登录、会话、权限、异步处理、PDF/DOCX、扫描 PDF OCR、多级审批、法务指派、催办、通知、风险继承、PDF/DOCX 报告、规则集模拟发布、审计和 60 例评测。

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

验证登录、通知、合同审阅、报告下载、多级审批、规则治理、离线评测、移动端布局、横向溢出和浏览器运行错误。截图输出到 `screenshots/`。

## 关键假设与边界

1. 本地开发默认 SQLite，正式部署使用 PostgreSQL 16。SQLite 只用于测试和单机演示。
2. OpenAI 或其他外部大模型未接入。字段抽取和风险规则是可解释的确定性实现，便于离线运行和回归。
3. RapidOCR 使用本地模型，不把合同文件上传第三方服务。
4. 当前评测集包含 60 个脱敏法律文本样例，组织和标识均为合成数据；仓库中没有客户真实合同。
5. 规则是 V2 试点基线，不构成法律意见。企业法务应确认本地规则、金额阈值和审批路由。
6. 登录使用账号密码和 scrypt，未接入企业 SSO。生产接入时应替换为 OIDC/SAML 或企业身份网关。
7. 登录限流为单进程内存实现。多进程生产环境应迁移到 Redis 或网关限流。
8. 文件本地保存，生产应迁移到 MinIO/S3，并增加恶意文件扫描、加密和保留策略。
9. 审计记录当前可查询、不可在业务界面修改，但未实现外部 WORM 存储或区块链式防篡改。
10. 第一版不包含 Word 插件、电子签章、自动法律结论、自动批准、自动覆盖原合同、多租户、Kubernetes 或 pgvector。

## 目录速览

```text
backend/
  app/
    api/ application/ auth/ parsers/ retrieval/ rules/ services/ tasks/ tools/ workflow/
  evaluation/
  migrations/
  scripts/
  tests/
frontend/
  scripts/smoke-ui.mjs
  src/components/
  src/lib/
docker-compose.yml
README.md
```
