# Contributing to 契约镜

感谢参与合同审阅与审批 Agent。提交代码前，请先确认改动属于项目当前范围：合同解析、字段抽取、规则检查、人工审批、版本对比、审计、离线评测和运行可观测性。

本项目是辅助审阅工具，不接受以下方向的贡献：

- 自动生成法律结论或自动批准合同。
- 未取得授权的真实合同、个人信息或客户数据。
- 绕过服务端权限、审批状态或审计记录的前端逻辑。
- 在仓库中保存密钥、令牌、生产数据库或上传合同。

## 开发环境

后端：

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt -r backend\requirements-dev.txt
cd backend
$env:PYTHONPATH = "."
..\.venv\Scripts\alembic.exe upgrade head
```

前端：

```powershell
cd frontend
npm ci
npm run build
```

本地启动方式、企业身份配置和 PostgreSQL 部署说明见 [README.md](README.md)。

## 提交前检查

```powershell
cd backend
$env:PYTHONPATH = "."
..\.venv\Scripts\python.exe -m pytest tests -q

cd ..\frontend
npm run build
```

修改前端交互或页面布局时，请同时运行：

```powershell
$env:APP_URL = "http://127.0.0.1:3345"
npm run smoke:ui
```

## 变更要求

1. 从 `main` 创建独立分支，例如 `codex/fix-approval-dialog`。
2. 保持改动聚焦，不在同一个 PR 中混入无关重构。
3. 新增或修改业务规则时，同步增加测试和 README 说明。
4. API 变更必须保持权限、CSRF、状态流转和审计边界。
5. 前端不能替代服务端做最终权限判断。
6. 禁止提交调试令牌、真实合同、生产凭据、日志中的个人信息或 `.env` 文件。
7. 数据库结构变化必须提供 Alembic 迁移。

## Pull Request 内容

PR 描述建议包含：

- 问题背景和用户影响。
- 具体改动范围。
- 数据库或 API 兼容性说明。
- 已执行的测试命令和结果。
- 前端改动截图或录屏。
- 尚未覆盖的边界和后续工作。

## 提交信息

推荐使用清晰的动词开头：

```text
feat: add configurable approval templates
fix: prevent revision upload during review
docs: document authorized evaluation data import
test: cover expired session handling
```

## 安全与数据

发现权限绕过、令牌泄漏、文件读取、审计缺失等安全问题时，不要先公开创建 Issue。请通过仓库所有者的 GitHub 联系方式私下报告，并在修复前限制复现数据的传播范围。

贡献一经合并，即表示同意按本仓库的 MIT License 发布。
