import { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  BellRing,
  CalendarClock,
  Check,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  CircleDot,
  Clock3,
  Download,
  FileDown,
  FileClock,
  FileUp,
  GitCompareArrows,
  History,
  ListChecks,
  Link2,
  LoaderCircle,
  MessageSquareText,
  RotateCcw,
  Scale,
  ShieldAlert,
  Sparkles,
  Upload,
  UserRound,
  XCircle,
} from "lucide-react";
import { api } from "../lib/api";
import {
  DECISION_LABELS,
  RISK_STATUS_LABELS,
  STATUS_LABELS,
  formatAmount,
  formatDate,
  formatRelative,
} from "../lib/format";
import {
  ActionLabel,
  Avatar,
  Confidence,
  EmptyState,
  LoadingBlock,
  RiskBadge,
  RiskStatusBadge,
  SeverityBadge,
  StatusBadge,
  TypeBadge,
  Modal,
  SelectMenu,
} from "./UI";
import { CommentDialog, RiskDialog, decisionDialogCopy } from "./Dialogs";
import { ApprovalsView } from "./ApprovalsView";
import { CompareView } from "./CompareView";
import {
  LEAD_ROLES,
  RISK_REVIEWER_ROLES,
  ROLE_ADMIN,
  ROLE_FINANCE,
  ROLE_LEGAL,
  ROLE_SUBMITTER,
} from "../lib/roles";
import { isProcessing } from "../lib/tasks";

const TABS = [
  { id: "review", label: "风险审阅", icon: ShieldAlert },
  { id: "compare", label: "版本对比", icon: GitCompareArrows },
  { id: "approvals", label: "审批记录", icon: CheckCircle2 },
  { id: "audit", label: "审计轨迹", icon: History },
];

const RISK_FILTERS = [
  { id: "all", label: "全部" },
  { id: "OPEN", label: "待处理" },
  { id: "HIGH", label: "高风险" },
];

function fieldValue(field, currency = "CNY") {
  if (field.value == null || field.value === "") return "未识别";
  if (field.key === "amount") return formatAmount(field.value, currency);
  if (typeof field.value === "object") return JSON.stringify(field.value);
  return String(field.value);
}

function toDateTimeLocal(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  const pad = (number) => String(number).padStart(2, "0");
  return [
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`,
    `${pad(date.getHours())}:${pad(date.getMinutes())}`,
  ].join("T");
}

function HighlightedText({ text, quote }) {
  if (!quote) return <>{text}</>;
  const candidates = [quote, quote.slice(0, 70), quote.slice(0, 35)].filter(Boolean);
  for (const candidate of candidates) {
    const index = text.indexOf(candidate);
    if (index >= 0) {
      return (
        <>
          {text.slice(0, index)}
          <mark className="document-highlight">{text.slice(index, index + candidate.length)}</mark>
          {text.slice(index + candidate.length)}
        </>
      );
    }
  }
  return <>{text}</>;
}

function MiniStat({ label, value, icon: Icon }) {
  return (
    <span className="workspace-stat">
      {Icon && <Icon size={15} />}
      <span>{label}</span>
      <strong>{value}</strong>
    </span>
  );
}

function ReviewView({
  contract,
  risk,
  setSelectedRisk,
  currentUser,
  onRiskUpdate,
}) {
  const version = contract.current_version;
  const [page, setPage] = useState(1);
  const [riskFilter, setRiskFilter] = useState("all");
  const risks = version.risks || [];
  const rules = version.rule_results || [];
  const pageData = version.pages?.find((item) => item.page === page) || version.pages?.[0];

  useEffect(() => {
    setPage(risk?.page || 1);
  }, [risk?.id, risk?.page, contract.id]);

  const visibleRisks = useMemo(() => {
    if (riskFilter === "HIGH") return risks.filter((item) => item.severity === "HIGH");
    if (riskFilter === "OPEN") return risks.filter((item) => item.status === "OPEN");
    return risks;
  }, [riskFilter, risks]);

  const passing = rules.filter((item) => item.status === "PASS").length;
  const canReview = RISK_REVIEWER_ROLES.has(currentUser.role);
  const pageCount = version.page_count || 1;

  function selectRisk(item) {
    setSelectedRisk(item);
    setPage(item.page || 1);
  }

  return (
    <div className="review-layout page-enter">
      <aside className="risk-rail">
        <div className="rail-heading">
          <div>
            <span className="eyebrow">FINDINGS</span>
            <h2>风险定位</h2>
          </div>
          <span className="risk-total">{risks.length}</span>
        </div>
        <div className="mini-filter">
          {RISK_FILTERS.map((item) => (
            <button
              type="button"
              className={riskFilter === item.id ? "active" : ""}
              key={item.id}
              onClick={() => setRiskFilter(item.id)}
            >
              {item.label}
            </button>
          ))}
        </div>
        <div className="risk-list">
          {visibleRisks.length === 0 ? (
            <EmptyState
              icon={CheckCircle2}
              title={risks.length === 0 ? "未发现拦截项" : "当前筛选为空"}
              description={risks.length === 0 ? `${rules.length} 条规则检查完成。` : "切换筛选条件查看其他风险。"}
            />
          ) : (
            visibleRisks.map((item, index) => {
              const active = risk?.id === item.id;
              return (
                <article
                  className={`risk-card ${active ? "active" : ""} severity-${item.severity.toLowerCase()}`}
                  key={item.id}
                  style={{ "--delay": `${Math.min(index, 8) * 28}ms` }}
                >
                  <button type="button" className="risk-card-summary" onClick={() => selectRisk(item)}>
                    <span className="risk-index">{String(index + 1).padStart(2, "0")}</span>
                    <span>
                      <span className="risk-meta">
                        <SeverityBadge severity={item.severity} />
                        <RiskStatusBadge status={item.status} />
                      </span>
                      <strong>{item.title}</strong>
                      <small>{item.rule_code} · 第 {item.page} 页</small>
                    </span>
                    <ChevronRight size={16} />
                  </button>
                  {active && (
                    <div className="risk-expanded">
                      <p>{item.summary}</p>
                      {item.quote && <blockquote>{item.quote}</blockquote>}
                      <div className="suggestion">
                        <MessageSquareText size={15} />
                        <div>
                          <span>修改建议</span>
                          <p>{item.suggestion}</p>
                        </div>
                      </div>
                      <div className="approver-line">
                        <span>审批角色</span>
                        <strong>{item.approver_role}</strong>
                      </div>
                      {item.status_note && (
                        <div className="risk-note">
                          <strong>{RISK_STATUS_LABELS[item.status]}</strong>
                          <span>{item.status_note}</span>
                        </div>
                      )}
                      {item.inherited_from_risk_id && (
                        <div className="risk-inherited">
                          <Link2 size={13} />
                          从上一版本继承风险处置
                        </div>
                      )}
                      {canReview && (
                        <div className="risk-actions">
                          <button
                            type="button"
                            className="action-chip accept"
                            onClick={() => onRiskUpdate("risk", item, "ACCEPTED")}
                          >
                            <Check size={14} /> 接受
                          </button>
                          <button
                            type="button"
                            className="action-chip mitigate"
                            onClick={() => onRiskUpdate("risk", item, "MITIGATED")}
                          >
                            <RotateCcw size={14} /> 缓解
                          </button>
                          <button
                            type="button"
                            className="action-chip dismiss"
                            onClick={() => onRiskUpdate("risk", item, "DISMISSED")}
                          >
                            <XCircle size={14} /> 排除
                          </button>
                        </div>
                      )}
                    </div>
                  )}
                </article>
              );
            })
          )}
        </div>
        <div className="rule-pass-strip">
          <CheckCircle2 size={16} />
          <span>规则检查</span>
          <strong>{passing} / {rules.length} 通过</strong>
        </div>
      </aside>

      <section className="document-panel">
        <div className="document-toolbar">
          <div>
            <span className="eyebrow">SOURCE DOCUMENT</span>
            <strong>{version.filename}</strong>
            <span className="parse-mode-line">
              {version.parse_mode}
              {version.ocr_page_count > 0 && ` · OCR ${version.ocr_page_count} 页 · 置信度 ${Math.round((version.ocr_confidence || 0) * 100)}%`}
            </span>
          </div>
          <div className="page-controls">
            <button
              type="button"
              className="icon-button"
              onClick={() => setPage((current) => Math.max(1, current - 1))}
              disabled={page <= 1}
              aria-label="上一页"
              title="上一页"
            >
              <ChevronLeft size={17} />
            </button>
            <span><b>{page}</b> / {pageCount}</span>
            <button
              type="button"
              className="icon-button"
              onClick={() => setPage((current) => Math.min(pageCount, current + 1))}
              disabled={page >= pageCount}
              aria-label="下一页"
              title="下一页"
            >
              <ChevronRight size={17} />
            </button>
          </div>
        </div>
        <div className="paper-stage">
          <article className="paper">
            <div className="paper-meta">
              <span>{contract.title}</span>
              <span>第 {page} 页</span>
            </div>
            <div className="paper-body">
              {pageData ? (
                <HighlightedText text={pageData.text} quote={risk?.quote} />
              ) : (
                <span className="muted-copy">当前页面没有可展示的文字。</span>
              )}
            </div>
            <div className="paper-footer">
              <span>原始文件只读</span>
              <span>SHA-256 · {version.sha256?.slice(0, 12)}</span>
            </div>
          </article>
        </div>
      </section>

      <aside className="field-rail">
        <div className="rail-heading">
          <div>
            <span className="eyebrow">EXTRACTED FIELDS</span>
            <h2>关键字段</h2>
          </div>
          <Sparkles size={17} />
        </div>
        <div className="field-list">
          {version.extracted_fields.map((field) => (
            <button
              type="button"
              className={`field-item ${field.status === "MISSING" ? "missing" : ""}`}
              key={field.key}
              onClick={() => setPage(field.page || 1)}
              title={field.evidence || field.label}
            >
              <span className="field-label">
                {field.label}
                {field.page && <small>P{field.page}</small>}
              </span>
              <strong>{fieldValue(field, contract.currency)}</strong>
              <Confidence value={field.confidence} />
            </button>
          ))}
        </div>
        <div className="field-footnote">
          <Scale size={17} />
          <p>字段和风险均保留页码与原文证据，供人工复核。</p>
        </div>
      </aside>
    </div>
  );
}

function AuditView({ contract }) {
  if (!contract.audit_events.length) {
    return <EmptyState icon={History} title="暂无审计记录" />;
  }
  return (
    <div className="audit-timeline page-enter">
      {contract.audit_events.map((event, index) => (
        <article className="audit-event" key={event.id}>
          <div className="audit-rail">
            <span>{String(index + 1).padStart(2, "0")}</span>
            {index < contract.audit_events.length - 1 && <i />}
          </div>
          <div className="audit-content">
            <header>
              <ActionLabel action={event.action} />
              <time>{formatDate(event.created_at, true)}</time>
            </header>
            <p>{event.summary}</p>
            <div className="audit-actor">
              <Avatar user={event.actor} size="xs" />
              <span>{event.actor?.name}</span>
              <span>{formatRelative(event.created_at)}</span>
            </div>
          </div>
        </article>
      ))}
    </div>
  );
}

function SubmitApprovalDialog({ open, onClose, legalUsers, onSubmit }) {
  const [comment, setComment] = useState("已完成业务核对，请法务审阅风险条款。");
  const [assignedLegalId, setAssignedLegalId] = useState("");
  const [dueAt, setDueAt] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const legalOptions = legalUsers.map((user) => ({
    value: user.id,
    label: user.name,
    hint: user.title,
  }));

  useEffect(() => {
    if (!open) return;
    setAssignedLegalId(legalUsers[0]?.id || "");
    setDueAt("");
    setError("");
  }, [open, legalUsers]);

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await onSubmit({
        comment: comment.trim(),
        assignedLegalId: assignedLegalId || null,
        dueAt: dueAt ? new Date(dueAt).toISOString() : null,
      });
      onClose();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal open={open} onClose={busy ? () => {} : onClose} title="提交人工审批" eyebrow="HUMAN REVIEW ROUTE">
      <form className="dialog-form" onSubmit={submit}>
        <p className="dialog-description">系统将根据合同类型、金额和风险等级生成审批步骤。提交人不能审批自己的合同。</p>
        <div className="form-field">
          <span>负责法务</span>
          <SelectMenu
            value={assignedLegalId}
            onChange={setAssignedLegalId}
            options={legalOptions}
            placeholder="暂无可选法务"
            ariaLabel="负责法务"
          />
        </div>
        <label className="form-field">
          <span>审批截止时间</span>
          <input type="datetime-local" value={dueAt} onChange={(event) => setDueAt(event.target.value)} />
        </label>
        <label className="form-field">
          <span>提交说明</span>
          <textarea rows={4} value={comment} onChange={(event) => setComment(event.target.value)} maxLength={1000} />
          <small>{comment.length} / 1000</small>
        </label>
        {error && <div className="form-error"><AlertTriangle size={16} />{error}</div>}
        <div className="dialog-actions">
          <button type="button" className="button button-ghost" onClick={onClose} disabled={busy}>取消</button>
          <button type="submit" className="button button-primary" disabled={busy || comment.trim().length < 2}>
            {busy ? <LoaderCircle size={16} className="spin" /> : <FileUp size={16} />}
            {busy ? "正在提交" : "提交审批"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

function AssignmentDialog({ open, onClose, legalUsers, initialId, initialDue, onSubmit }) {
  const [legalId, setLegalId] = useState(initialId || "");
  const [dueAt, setDueAt] = useState(() => toDateTimeLocal(initialDue));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const legalOptions = legalUsers.map((user) => ({
    value: user.id,
    label: user.name,
    hint: user.title,
  }));

  useEffect(() => {
    if (!open) return;
    setLegalId(initialId || legalUsers[0]?.id || "");
    setDueAt(toDateTimeLocal(initialDue));
    setError("");
  }, [open, initialId, initialDue, legalUsers]);

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await onSubmit(legalId, dueAt ? new Date(dueAt).toISOString() : null);
      onClose();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal open={open} onClose={busy ? () => {} : onClose} title="指派法务与截止时间" eyebrow="LEGAL ASSIGNMENT">
      <form className="dialog-form" onSubmit={submit}>
        <div className="form-field">
          <span>负责法务</span>
          <SelectMenu
            value={legalId}
            onChange={setLegalId}
            options={legalOptions}
            placeholder="暂无可选法务"
            ariaLabel="负责法务"
          />
        </div>
        <label className="form-field">
          <span>审批截止时间</span>
          <input type="datetime-local" value={dueAt} onChange={(event) => setDueAt(event.target.value)} />
        </label>
        {error && <div className="form-error"><AlertTriangle size={16} />{error}</div>}
        <div className="dialog-actions">
          <button type="button" className="button button-ghost" onClick={onClose} disabled={busy}>取消</button>
          <button type="submit" className="button button-primary" disabled={busy || !legalId}>
            {busy ? <LoaderCircle size={16} className="spin" /> : <UserRound size={16} />}
            {busy ? "正在指派" : "确认指派"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

export default function ContractWorkspace({
  contract,
  loading,
  error,
  currentUser,
  users = [],
  onBack,
  onRefresh,
  onUploadRevision,
  onDownload,
  onSubmitContract,
  onDecision,
  onAssign,
  onTransfer,
  onRemind,
  onRiskUpdate,
  onExportReport,
  onRetryProcessing,
}) {
  const [tab, setTab] = useState("review");
  const [selectedRisk, setSelectedRisk] = useState(null);
  const [dialog, setDialog] = useState(null);

  useEffect(() => {
    setSelectedRisk(contract?.current_version?.risks?.[0] || null);
    setTab("review");
  }, [contract?.id]);

  useEffect(() => {
    if (!selectedRisk && contract?.current_version?.risks?.length) {
      setSelectedRisk(contract.current_version.risks[0]);
    }
  }, [contract?.current_version?.risks, selectedRisk]);

  if (loading) {
    return <div className="workspace-loading"><LoadingBlock label="正在打开合同审阅" /></div>;
  }
  if (error || !contract) {
    return (
      <div className="workspace-error">
        <EmptyState
          icon={AlertTriangle}
          title="合同无法打开"
          description={error || "合同不存在或当前角色没有访问权限。"}
          action={<button type="button" className="button button-secondary" onClick={onBack}>返回合同总览</button>}
        />
      </div>
    );
  }

  const isOwner = contract.owner?.id === currentUser.id;
  const canUpload =
    (currentUser.role === ROLE_ADMIN
      || (currentUser.role === ROLE_SUBMITTER && isOwner)) &&
    ["DRAFT", "CHANGES_REQUESTED", "REJECTED", "APPROVED"].includes(contract.status) &&
    !isProcessing(contract);
  const canSubmit =
    canUpload &&
    contract.processing_status === "COMPLETED" &&
    ["DRAFT", "CHANGES_REQUESTED", "REJECTED"].includes(contract.status);
  const currentStep = contract.current_approval_step;
  const canDecide =
    contract.status === "PENDING_REVIEW" &&
    currentStep?.status === "PENDING" &&
    (currentUser.role === ROLE_ADMIN ||
      (currentUser.role === currentStep.role_required &&
        (!currentStep.assignee || currentStep.assignee.id === currentUser.id)));
  const canAssign = LEAD_ROLES.has(currentUser.role);
  const canRemind = canAssign && contract.status === "PENDING_REVIEW";
  const currentVersion = contract.current_version;
  const decisionCopy = dialog?.type === "decision" ? decisionDialogCopy(dialog.decision) : null;
  const legalUsers = users.filter(
    (user) => user.role === ROLE_LEGAL && user.is_active !== false,
  );
  const failedJob = contract.processing_jobs?.find((job) => job.status === "FAILED");
  const processing = isProcessing(contract);

  function openRiskDialog(_kind, risk, status) {
    setDialog({ type: "risk", risk, status });
  }

  return (
    <div className="workspace page-enter">
      <div className="workspace-breadcrumb">
        <button type="button" onClick={onBack}><ArrowLeft size={16} />合同总览</button>
        <span>/</span>
        <span>{contract.title}</span>
        <button type="button" className="refresh-button" onClick={onRefresh} title="刷新合同" aria-label="刷新合同">
          <RotateCcw size={15} />
        </button>
      </div>

      <header className="workspace-header">
        <div className="workspace-title">
          <div className="workspace-kicker">
            <TypeBadge type={contract.contract_type} />
            <StatusBadge status={contract.status} />
            <span className="version-chip"><FileClock size={13} /> v{contract.latest_version_no}</span>
          </div>
          <h1>{contract.title}</h1>
          <p>{contract.counterparty || "相对方未识别"} · {contract.owner?.name} 提交</p>
        </div>
        <div className="workspace-actions">
          <button type="button" className="button button-ghost" onClick={onDownload}>
            <Download size={16} /> 原始文件
          </button>
          <button type="button" className="button button-ghost" onClick={() => setDialog({ type: "reports" })}>
            <FileDown size={16} /> 导出
          </button>
          {canAssign && (
            <button type="button" className="button button-ghost" onClick={() => setDialog({ type: "assign" })}>
              <UserRound size={16} /> 指派法务
            </button>
          )}
          {canRemind && (
            <button type="button" className="button button-ghost" onClick={() => setDialog({ type: "remind" })}>
              <BellRing size={16} /> 催办
            </button>
          )}
          {canUpload && (
            <button type="button" className="button button-secondary" onClick={onUploadRevision}>
              <Upload size={16} /> 上传修订
            </button>
          )}
          {canSubmit && (
            <button type="button" className="button button-primary" onClick={() => setDialog({ type: "submit" })}>
              <FileUp size={16} /> 提交审批
            </button>
          )}
        </div>
      </header>

      {processing && (
        <div className="processing-banner">
          <LoaderCircle size={18} className="spin" />
          <div>
            <strong>合同正在异步处理</strong>
            <span>{contract.processing_jobs?.[0]?.status || contract.processing_status} · 进度 {contract.processing_jobs?.[0]?.progress || 0}%</span>
          </div>
          <button type="button" onClick={onRefresh}>刷新状态</button>
        </div>
      )}
      {failedJob && (
        <div className="processing-banner failed">
          <AlertTriangle size={18} />
          <div><strong>处理失败</strong><span>{failedJob.error || "解析或 OCR 未完成"}</span></div>
          <button type="button" onClick={onRetryProcessing}>重试任务</button>
        </div>
      )}
      {currentVersion?.parse_warnings?.length > 0 && (
        <div className="parse-warning">
          <AlertTriangle size={16} />
          {currentVersion.parse_warnings.join("；")}
        </div>
      )}

      <div className="workspace-stats">
        <MiniStat label="风险评分" value={<RiskBadge level={contract.risk_level} score={contract.risk_score} />} icon={AlertTriangle} />
        <MiniStat label="待处理" value={`${contract.open_risk_count} 项`} icon={CircleDot} />
        <MiniStat label="合同金额" value={formatAmount(contract.amount, contract.currency)} icon={Scale} />
        <MiniStat label="页数" value={`${contract.page_count} 页`} icon={FileClock} />
        <MiniStat label="法务负责人" value={contract.legal_owner?.name || "待分配"} icon={UserRound} />
        <MiniStat label="审批截止" value={contract.due_at ? formatDate(contract.due_at, true) : "未设置"} icon={CalendarClock} />
        <MiniStat label="最近更新" value={formatRelative(contract.updated_at)} icon={Clock3} />
      </div>

      {canDecide && (
        <section className="decision-deck">
          <div>
            <span className="eyebrow">HUMAN DECISION REQUIRED</span>
            <strong>当前步骤：{currentStep?.role_required === ROLE_LEGAL ? "法务审批" : currentStep?.role_required === ROLE_FINANCE ? "财务审批" : "法务主管审批"}</strong>
            <p>{currentStep?.assignee?.name || "待分配"} · 第 {currentStep?.round_no} 轮第 {currentStep?.step_no} 步。系统结论仅用于辅助判断。</p>
          </div>
          <div className="decision-actions">
            <button type="button" className="decision-button return" onClick={() => setDialog({ type: "decision", decision: "RETURNED" })}>
              <RotateCcw size={17} /> 退回修订
            </button>
            <button type="button" className="decision-button reject" onClick={() => setDialog({ type: "decision", decision: "REJECTED" })}>
              <XCircle size={17} /> 拒绝
            </button>
            <button type="button" className="decision-button approve" onClick={() => setDialog({ type: "decision", decision: "APPROVED" })}>
              <CheckCircle2 size={17} /> 批准合同
            </button>
          </div>
        </section>
      )}

      {contract.status === "CHANGES_REQUESTED" && (
        <div className="state-callout return">
          <RotateCcw size={18} />
          <div>
            <strong>合同已退回修订</strong>
            <span>{contract.approvals[0]?.comment || "请根据审批意见修订后上传新版本。"}</span>
          </div>
        </div>
      )}
      {contract.status === "APPROVED" && (
        <div className="state-callout approved">
          <CheckCircle2 size={18} />
          <div>
            <strong>当前版本已人工批准</strong>
            <span>审批结论已记录；上传新版本会重新进入审阅流程。</span>
          </div>
        </div>
      )}

      <nav className="workspace-tabs" aria-label="合同视图">
        {TABS.map((item) => {
          const Icon = item.icon;
          return (
            <button
              type="button"
              key={item.id}
              className={tab === item.id ? "active" : ""}
              onClick={() => setTab(item.id)}
            >
              <Icon size={16} />
              {item.label}
              {item.id === "compare" && <span>{contract.version_count - 1}</span>}
            </button>
          );
        })}
      </nav>

      <div className="workspace-content">
        {tab === "review" && (
          <ReviewView
            contract={contract}
            risk={selectedRisk}
            setSelectedRisk={setSelectedRisk}
            currentUser={currentUser}
            onRiskUpdate={openRiskDialog}
          />
        )}
        {tab === "compare" && <CompareView contract={contract} />}
        {tab === "approvals" && (
          <ApprovalsView
            contract={contract}
            currentUser={currentUser}
            users={users}
            onTransfer={onTransfer}
          />
        )}
        {tab === "audit" && <AuditView contract={contract} />}
      </div>

      <SubmitApprovalDialog
        open={dialog?.type === "submit"}
        onClose={() => setDialog(null)}
        legalUsers={legalUsers}
        onSubmit={onSubmitContract}
      />

      <CommentDialog
        open={dialog?.type === "decision"}
        onClose={() => setDialog(null)}
        title={decisionCopy?.title || "审批合同"}
        eyebrow={`HUMAN DECISION · v${contract.latest_version_no}`}
        description={decisionCopy?.description}
        submitLabel={decisionCopy?.submitLabel || "确认"}
        tone={decisionCopy?.tone || "primary"}
        onSubmit={(comment) => onDecision(dialog.decision, comment)}
      />

      <AssignmentDialog
        open={dialog?.type === "assign"}
        onClose={() => setDialog(null)}
        legalUsers={legalUsers}
        initialId={contract.assigned_legal?.id}
        initialDue={contract.due_at}
        onSubmit={onAssign}
      />

      <CommentDialog
        open={dialog?.type === "remind"}
        onClose={() => setDialog(null)}
        title="催办当前审批人"
        eyebrow={`ROUND ${contract.approval_round} · REMINDER`}
        description="催办会向当前步骤负责人发送站内通知，并写入审计记录。"
        submitLabel="发送催办"
        initialComment="该合同审批即将到期，请优先处理。"
        onSubmit={onRemind}
      />

      <Modal open={dialog?.type === "reports"} onClose={() => setDialog(null)} title="导出审阅文件" eyebrow="TRACEABLE EXPORTS">
        <div className="dialog-form report-export-grid">
          <p className="dialog-description">导出不会修改原始合同。文件包含当前版本的风险、证据、处置和审批记录，并记录审计事件。</p>
          <button type="button" className="report-export-card" onClick={() => onExportReport("review", "pdf")}>
            <FileDown size={21} /><span><strong>审阅报告 PDF</strong><small>适合归档与审批传阅</small></span>
          </button>
          <button type="button" className="report-export-card" onClick={() => onExportReport("review", "docx")}>
            <FileDown size={21} /><span><strong>审阅报告 DOCX</strong><small>适合内部修订引用</small></span>
          </button>
          <button type="button" className="report-export-card" onClick={() => onExportReport("memo", "pdf")} disabled={contract.version_count < 2}>
            <GitCompareArrows size={21} /><span><strong>修订备忘录 PDF</strong><small>{contract.version_count < 2 ? "需要至少两个版本" : "字段、条款与风险变化"}</small></span>
          </button>
          <button type="button" className="report-export-card" onClick={() => onExportReport("memo", "docx")} disabled={contract.version_count < 2}>
            <GitCompareArrows size={21} /><span><strong>修订备忘录 DOCX</strong><small>{contract.version_count < 2 ? "需要至少两个版本" : "适合发给业务修订"}</small></span>
          </button>
        </div>
      </Modal>

      <RiskDialog
        open={dialog?.type === "risk"}
        onClose={() => setDialog(null)}
        risk={dialog?.risk}
        status={dialog?.status}
        onSubmit={(status, note) => onRiskUpdate(dialog.risk.id, status, note)}
      />
    </div>
  );
}
