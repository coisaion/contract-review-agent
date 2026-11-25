# 契约镜：合同审阅与审批 Agent MVP

一个面向企业合同审阅场景的本地 Web 应用。系统支持上传 PDF/DOCX，解析文本、页码和条款，抽取关键字段，执行合同类型规则检查，保留原文证据，记录人工审批、风险处置、版本对比和完整审计轨迹。

系统定位是辅助审阅。它不会自动批准合同，不会给出替代律师的法律结论，也不会覆盖或改写原始合同文件。

## 已实现能力

- 上传文字型 PDF 或 DOCX，单文件默认上限 20 MB。
- 按页解析文本，识别条款结构，扫描件会明确提示暂不支持 OCR。
- 抽取合同类型、合同方、金额、币种、生效日、到期日、付款周期、自动续约、通知期、责任上限、适用法律和保密期限。
- NDA 8 条、采购合同 9 条、服务合同 9 条可配置规则，均给出严重级别、页码、原文引用、解释、修改建议和审批角色。
- 提交人、法务、管理员三种角色与后端权限检查。
- 人工提交审批、批准、拒绝、退回修订，并强制记录审批意见。
- 法务可记录风险接受、缓解或排除状态及处置说明。
- 上传修订版本后重新解析和审阅，比较字段、条款、完整文本和风险变化。
- 全量审计事件：上传、审阅、提交、审批、风险处置、规则更新、离线评测。
- 管理员规则维护、全局审计日志和离线评测页面。
- 固定样例集与版本回归门槛，可经 API、Web 或 CLI 运行。
- SQLite 本地即开即用，Docker Compose 提供 PostgreSQL 部署。

## 技术架构

```text
React + Vite
      |
      v
FastAPI API
      |
      v
Application Service
  ContractService / EvaluationService
      |
      v
Workflow Agent
  ReviewAgent
      |
      +--> Parsers: PyMuPDF / python-docx
      +--> Retrieval: fields + evidence locator
      +--> Rules: configurable deterministic checkers
      +--> Tools: comparison / local file storage
      |
      v
SQLAlchemy 2.x
SQLite (local) / PostgreSQL (Docker Compose)
```

模块边界：

- `backend/app/api/`：HTTP 路由和请求校验。
- `backend/app/application/`：事务、权限、状态机、序列化。
- `backend/app/workflow/`：审阅 Agent 编排。
- `backend/app/parsers/`：PDF/DOCX 文本、页码和条款解析。
- `backend/app/retrieval/`：字段抽取与证据定位。
- `backend/app/rules/`：规则定义和检查器。
- `backend/app/tools/`：版本比较和文件存储。
- `backend/app/services/`：初始化数据、离线评测。
- `backend/evaluation/`：固定评测集和回归阈值。
- `frontend/src/`：审阅工作台、审批、对比和治理界面。

## 本地启动

当前仓库已经包含 Python 虚拟环境时，可直接执行：

```powershell
cd C:\Users\coisaion\Desktop\hetong
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt -r backend\requirements-dev.txt

cd frontend
npm ci
npm run build
cd ..

.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

打开 [http://127.0.0.1:8000](http://127.0.0.1:8000)。FastAPI 文档位于 [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)。

本地默认使用 SQLite，数据库和原始文件保存在根目录 `data/`。首次启动会创建用户、规则和三份不同类型的演示合同。

### 前后端分离开发

终端 1：

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload --port 8000
```

终端 2：

```powershell
cd frontend
npm run dev
```

打开 [http://127.0.0.1:5173](http://127.0.0.1:5173)。Vite 会把 `/api` 代理到 `127.0.0.1:8000`。

## Docker Compose

```powershell
docker compose up --build
```

打开 [http://127.0.0.1:8080](http://127.0.0.1:8080)。Compose 使用 PostgreSQL 16、独立 API 容器、Nginx 前端和持久化文件卷。

## 演示身份

MVP 没有接入企业 SSO。前端通过 `X-User-Id` 请求头切换演示身份；这是明确的 MVP 边界，不应直接用于生产。

| 身份 | 用户 ID | 能力 |
| --- | --- | --- |
| 林知夏 | `user-submitter` | 上传、查看自己的合同、上传修订、提交审批 |
| 周砚 | `user-legal` | 查看全部合同、处置风险、批准/拒绝/退回 |
| 陈衡 | `user-admin` | 全部权限、规则维护、全局审计、离线评测 |

接口调用示例：

```powershell
Invoke-RestMethod `
  -Uri http://127.0.0.1:8000/api/contracts `
  -Headers @{ "X-User-Id" = "user-legal" }
```

## 核心接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `GET` | `/api/health` | 服务健康检查 |
| `GET` | `/api/contracts` | 按角色返回合同组合 |
| `POST` | `/api/contracts` | 上传合同并触发解析、抽取和规则审阅 |
| `GET` | `/api/contracts/{id}` | 合同详情、当前版本、风险和审计 |
| `POST` | `/api/contracts/{id}/submit` | 提交人工审批 |
| `POST` | `/api/contracts/{id}/approvals` | 人工批准、拒绝或退回 |
| `PATCH` | `/api/contracts/{id}/risks/{risk_id}` | 更新风险处置状态 |
| `POST` | `/api/contracts/{id}/versions` | 上传修订版本并重新审阅 |
| `GET` | `/api/contracts/{id}/versions/{no}/comparison` | 字段、条款和风险差异 |
| `GET` | `/api/admin/rules` | 规则配置读取 |
| `PATCH` | `/api/admin/rules/{id}` | 管理员更新规则 |
| `GET` | `/api/audit-events` | 管理员查看全局审计 |
| `POST` | `/api/evaluations/run` | 管理员运行离线评测 |

## 离线评测

内置评测集位于 `backend/evaluation/baseline.json`，回归门槛位于 `backend/evaluation/regression-baseline.json`。评测计算：

- 字段准确率。
- 风险项精确率、召回率和 F1。
- 案例完全命中率。
- 严重级别准确率。

从 Web 进入“离线评测”并运行基线；也可以使用 CLI：

```powershell
cd C:\Users\coisaion\Desktop\hetong
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -m scripts.run_evaluation
```

命令在回归通过时返回 `0`，失败时返回 `1`，可直接接入 CI。

## 测试

后端：

```powershell
cd C:\Users\coisaion\Desktop\hetong
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -m pytest backend\tests -q
```

覆盖 DOCX/PDF 上传、规则检查、审批权限、状态机、风险处置、版本对比、规则维护、审计、演示数据和离线回归。

前端生产构建：

```powershell
cd frontend
npm run build
```

浏览器冒烟测试要求应用已在 `3344` 端口运行，或通过 `APP_URL` 指定：

```powershell
cd frontend
$env:APP_URL = "http://127.0.0.1:8000"
npm run smoke:ui
```

脚本使用本机 Chrome/Edge，验证桌面合同总览、高风险审阅、版本对比、规则库、离线评测、移动端布局、横向溢出和浏览器控制台错误，截图输出到 `screenshots/`。

## 关键假设与边界

1. 本地默认 SQLite 是为了零依赖演示；生产基线使用 Compose 中的 PostgreSQL。
2. 第一版只支持文字型 PDF、DOCX 和三类合同：NDA、采购合同、服务合同。扫描 PDF 的 OCR 留到后续阶段。
3. DOCX 没有可靠的固定分页信息，因此按约 2200 字符估算页数；PDF 使用实际页数。
4. 字段抽取和规则检查采用可解释的确定性实现，不调用外部大模型。这样可以离线运行、复现评测并定位证据。
5. 原文引用和页码来自解析文本。复杂表格、文本框、批注和合并单元格可能降低抽取准确率。
6. 规则是 MVP 起点，不构成法律意见。审批角色、阈值和规则文本必须由企业法务确认后再用于真实业务。
7. 用户身份通过 `X-User-Id` 模拟，没有密码、会话、SSO 或数据隔离。接入生产前必须替换为真实认证与授权。
8. 原始文件不可覆盖。每次修订创建新文件和新版本记录，首个版本的比对会返回明确错误。
9. 数据库时间采用 UTC，Web 展示使用浏览器本地时区。
10. 文件目前保存在本地目录或 Docker 卷；生产环境应改用对象存储并增加恶意文件扫描、加密和保留策略。

## 目录速览

```text
backend/
  app/
    api/ application/ parsers/ retrieval/ rules/ services/ tools/ workflow/
  evaluation/
  scripts/
  tests/
frontend/
  src/components/
  src/lib/
  scripts/smoke-ui.mjs
docker-compose.yml
README.md
```
