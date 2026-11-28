import { useState } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowDownRight,
  CheckCircle2,
  ChevronRight,
  FileJson,
  History,
  LoaderCircle,
  PlayCircle,
  Play,
  Plus,
  Save,
  Search,
  ShieldCheck,
  TestTube2,
} from "lucide-react";
import {
  ACTION_LABELS,
  TYPE_LABELS,
  formatDate,
  formatRelative,
} from "../lib/format";
import { Avatar, EmptyState, LoadingBlock, Modal, SelectMenu, TypeBadge } from "./UI";

const TYPE_ORDER = ["NDA", "PROCUREMENT", "SERVICE"];

const AUDIT_ACTIONS = [
  "ALL",
  "CONTRACT_UPLOADED",
  "APPROVAL_SUBMITTED",
  "APPROVAL_APPROVED",
  "RISK_STATUS_UPDATED",
  "RULE_UPDATED",
  "EVALUATION_RUN",
];
const AUDIT_ACTION_OPTIONS = AUDIT_ACTIONS.map((action) => ({
  value: action,
  label: action === "ALL" ? "全部事件" : ACTION_LABELS[action] || action,
  hint: action === "ALL" ? "显示所有审计事件" : action,
}));

export function AuditPanel({ events, loading }) {
  const [query, setQuery] = useState("");
  const [action, setAction] = useState("ALL");
  const visible = events.filter((event) => {
    if (action !== "ALL" && event.action !== action) return false;
    const term = query.trim().toLowerCase();
    if (!term) return true;
    return [event.summary, event.actor?.name, event.contract_id, event.action]
      .filter(Boolean)
      .some((value) => value.toLowerCase().includes(term));
  });

  return (
    <div className="admin-page page-enter">
      <section className="page-command">
        <div>
          <span className="eyebrow">AUDIT LEDGER</span>
          <h1>审计日志</h1>
          <p>上传、规则检查、风险处置、审批和评测均作为不可隐去的操作事件记录。</p>
        </div>
        <div className="ledger-stamp">
          <History size={20} />
          <span>LOCAL LEDGER</span>
          <strong>{events.length}</strong>
        </div>
      </section>
      <div className="admin-toolbar audit-toolbar">
        <SelectMenu
          className="audit-action-select"
          value={action}
          onChange={setAction}
          options={AUDIT_ACTION_OPTIONS}
          ariaLabel="事件类型"
        />
        <div className="search-field">
          <Search size={16} />
          <input
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="搜索事件、操作人或合同 ID"
            aria-label="搜索审计日志"
          />
        </div>
      </div>

      {loading ? (
        <LoadingBlock label="正在载入审计日志" />
      ) : visible.length === 0 ? (
        <EmptyState icon={History} title="没有匹配的审计事件" />
      ) : (
        <div className="audit-ledger">
          <div className="ledger-head">
            <span>时间</span>
            <span>事件</span>
            <span>操作人</span>
            <span>摘要</span>
            <span>对象</span>
          </div>
          {visible.map((event) => (
            <div className="ledger-row" key={event.id}>
              <time>{formatDate(event.created_at, true)}</time>
              <span className="event-code">{ACTION_LABELS[event.action] || event.action}</span>
              <span className="ledger-actor"><Avatar user={event.actor} size="xs" />{event.actor?.name}</span>
              <strong>{event.summary}</strong>
              <code>{event.contract_id || "全局治理"}</code>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
function MetricCell({ label, value, suffix, low }) {
  return (
    <div className={`eval-metric ${low ? "low" : ""}`}>
      <span>{label}</span>
      <strong>{value}</strong>
      <small>{suffix}</small>
    </div>
  );
}

export function EvaluationPanel({ evaluation, loading, onRun }) {
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");

  async function run() {
    setRunning(true);
    setError("");
    try {
      await onRun();
    } catch (err) {
      setError(err.message || "评测运行失败。");
    } finally {
      setRunning(false);
    }
  }

  const metrics = evaluation?.metrics;
  return (
    <div className="admin-page evaluation-page page-enter">
      <section className="page-command">
        <div>
          <span className="eyebrow">OFFLINE EVALUATION</span>
          <h1>离线评测</h1>
          <p>使用固定合同样例检查字段抽取、条款定位和风险识别，并以基线阈值阻止明显回归。</p>
        </div>
        <button type="button" className="button button-primary" onClick={run} disabled={running}>
          {running ? <LoaderCircle size={17} className="spin" /> : <Play size={17} />}
          {running ? "正在运行" : "运行 200+ 例评测"}
        </button>
      </section>

      {error && <div className="inline-error" role="alert"><AlertTriangle size={18} />{error}</div>}
      {loading ? (
        <LoadingBlock label="正在载入评测结果" />
      ) : !evaluation ? (
        <EmptyState
          icon={Activity}
          title="尚未运行评测"
          description="运行 201 份合成脱敏回归样例，验证字段抽取、风险识别和回归门槛。"
          action={<button type="button" className="button button-secondary" onClick={run}>运行首次评测</button>}
        />
      ) : (
        <>
          <section className={`regression-banner ${evaluation.status.toLowerCase()}`}>
            <span className="regression-icon">
              {evaluation.status === "PASS" ? <ShieldCheck size={24} /> : <AlertTriangle size={24} />}
            </span>
            <div>
              <span className="eyebrow">REGRESSION STATUS</span>
              <h2>{evaluation.status === "PASS" ? "回归门槛通过" : "检测到质量回归"}</h2>
              <p>{evaluation.dataset} · 运行于 {formatDate(evaluation.created_at, true)}</p>
            </div>
            <div className="regression-checks">
              {Object.entries(metrics.regression_checks || {}).map(([key, passed]) => (
                <span key={key} className={passed ? "pass" : "fail"}>
                  {passed ? <CheckCircle2 size={14} /> : <ArrowDownRight size={14} />}
                  {key.replaceAll("_", " ")}
                </span>
              ))}
            </div>
          </section>

          <section className="evaluation-metrics">
            <MetricCell label="字段准确率" value={`${Math.round(metrics.field_accuracy * 100)}%`} suffix={`${metrics.field_correct}/${metrics.field_total}`} low={metrics.field_accuracy < 0.9} />
            <MetricCell label="风险精确率" value={`${Math.round(metrics.finding_precision * 100)}%`} suffix="precision" low={metrics.finding_precision < 0.9} />
            <MetricCell label="风险召回率" value={`${Math.round(metrics.finding_recall * 100)}%`} suffix="recall" low={metrics.finding_recall < 0.9} />
            <MetricCell label="F1" value={`${Math.round(metrics.finding_f1 * 100)}%`} suffix="整体平衡" low={metrics.finding_f1 < 0.9} />
            <MetricCell label="误报率" value={`${Math.round((metrics.false_positive_rate || 0) * 100)}%`} suffix="false positive" low={(metrics.false_positive_rate || 0) > 0.1} />
            <MetricCell label="证据定位" value={`${Math.round((metrics.evidence_accuracy || 0) * 100)}%`} suffix={`${metrics.evidence_correct || 0}/${metrics.evidence_total || 0}`} low={(metrics.evidence_accuracy || 0) < 0.9} />
            <MetricCell label="案例命中" value={`${metrics.exact_case_matches}/${metrics.case_count}`} suffix="exact" />
          </section>
          <section className={`dataset-kind-note ${metrics.dataset_kind === "real_redacted" ? "real" : ""}`}>
            <ShieldCheck size={17} />
            <span>
              <strong>{metrics.dataset_kind === "real_redacted" ? "已授权真实脱敏数据" : "合成脱敏回归数据"}</strong>
              <small>
                {metrics.dataset_kind === "real_redacted"
                  ? `授权引用：${metrics.source_authorization_ref || "未记录"}`
                  : "用于确定性 CI 回归，不代表真实合同泛化能力。"}
              </small>
            </span>
          </section>
          {metrics.by_contract_type && (
            <section className="evaluation-metrics type-metrics">
              {Object.entries(metrics.by_contract_type).map(([contractType, item]) => (
                <MetricCell
                  key={contractType}
                  label={`${TYPE_LABELS[contractType] || contractType} · ${item.case_count} 例`}
                  value={`${Math.round(item.finding_recall * 100)}%`}
                  suffix={`召回 · 字段 ${Math.round(item.field_accuracy * 100)}% · 误报 ${Math.round(item.false_positive_rate * 100)}%`}
                  low={item.finding_recall < 0.85 || item.false_positive_rate > 0.15}
                />
              ))}
            </section>
          )}

          <section className="evaluation-cases">
            <div className="section-heading">
              <div>
                <span className="eyebrow">CASE RESULTS</span>
                <h2>样例明细</h2>
              </div>
              <FileJson size={18} />
            </div>
            {evaluation.results.map((result) => (
              <article className={`eval-case ${result.exact_risk_match ? "matched" : "mismatched"}`} key={result.id}>
                <header>
                  <div>
                    <span className={`case-status ${result.exact_risk_match ? "pass" : "fail"}`}>
                      {result.exact_risk_match ? <CheckCircle2 size={15} /> : <AlertTriangle size={15} />}
                      {result.exact_risk_match ? "完全命中" : "存在偏差"}
                    </span>
                    <strong>{result.title}</strong>
                    <small>{result.id}</small>
                  </div>
                  <TypeBadge type={result.contract_type_actual} />
                </header>
                <div className="case-findings">
                  <div>
                    <span>预期风险</span>
                    <p>{result.expected_risk_codes.join(" · ") || "无"}</p>
                  </div>
                  <div>
                    <span>实际风险</span>
                    <p>{result.actual_risk_codes.join(" · ") || "无"}</p>
                  </div>
                  {(result.missed_risk_codes.length > 0 || result.unexpected_risk_codes.length > 0) && (
                    <div className="case-delta">
                      <span>偏差</span>
                      <p>
                        {result.missed_risk_codes.length > 0 && `漏检：${result.missed_risk_codes.join("、")}`}
                        {result.missed_risk_codes.length > 0 && result.unexpected_risk_codes.length > 0 && "；"}
                        {result.unexpected_risk_codes.length > 0 && `多检：${result.unexpected_risk_codes.join("、")}`}
                      </p>
                    </div>
                  )}
                </div>
              </article>
            ))}
          </section>
        </>
      )}
    </div>
  );
}

export function RuleGovernancePanel({
  ruleSets,
  contracts,
  loading,
  onCreateDraft,
  onUpdateDraft,
  onSimulate,
  onPublish,
}) {
  const [type, setType] = useState("NDA");
  const [createOpen, setCreateOpen] = useState(false);
  const [draftName, setDraftName] = useState("");
  const [draftNotes, setDraftNotes] = useState("");
  const [selectedVersion, setSelectedVersion] = useState(null);
  const [rulesText, setRulesText] = useState("");
  const [simulation, setSimulation] = useState(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");

  const activeSet = ruleSets.find((item) => item.contract_type === type);
  const versions = [...(activeSet?.versions || [])].sort((a, b) => b.version_no - a.version_no);
  const published = versions.find((item) => item.status === "PUBLISHED");

  function openVersion(version) {
    setSelectedVersion(version);
    setRulesText("");
    setSimulation(null);
    setError("");
  }

  async function createDraft(event) {
    event.preventDefault();
    setBusy("create");
    setError("");
    try {
      const created = await onCreateDraft(type, {
        baseVersionId: published?.id,
        name: draftName,
        notes: draftNotes,
      });
      setCreateOpen(false);
      setDraftName("");
      setDraftNotes("");
      openVersion(created);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy("");
    }
  }

  async function saveDraft() {
    setBusy("save");
    setError("");
    try {
      const parsed = JSON.parse(rulesText);
      const updated = await onUpdateDraft(selectedVersion.id, { rules: parsed });
      openVersion(updated);
    } catch (err) {
      setError(err.message || "规则 JSON 无法保存。");
    } finally {
      setBusy("");
    }
  }

  async function runSimulation() {
    setBusy("simulate");
    setError("");
    try {
      const result = await onSimulate(selectedVersion.id);
      setSimulation(result);
      setSelectedVersion({ ...selectedVersion, status: "TESTING" });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy("");
    }
  }

  async function publishDraft() {
    setBusy("publish");
    setError("");
    try {
      await onPublish(selectedVersion.id, "历史合同模拟完成后发布");
      setSelectedVersion(null);
      setSimulation(null);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy("");
    }
  }

  return (
    <div className="admin-page rule-governance page-enter">
      <section className="page-command">
        <div>
          <span className="eyebrow">RULE SET VERSIONING</span>
          <h1>规则集治理</h1>
          <p>草稿不可直接影响生产规则；必须完成历史合同模拟后才能发布。</p>
        </div>
        <button type="button" className="button button-primary" onClick={() => setCreateOpen(true)}>
          <Plus size={17} /> 创建草稿
        </button>
      </section>

      <div className="admin-toolbar">
        <div className="segmented-control">
          {TYPE_ORDER.map((item) => (
            <button type="button" key={item} className={type === item ? "active" : ""} onClick={() => setType(item)}>
              {TYPE_LABELS[item]}
              <span>{ruleSets.find((set) => set.contract_type === item)?.versions.length || 0}</span>
            </button>
          ))}
        </div>
        <div className="rule-publish-state">
          <ShieldCheck size={16} />
          <span>当前生产版本</span>
          <strong>{published ? `v${published.version_no} · ${published.name}` : "未发布"}</strong>
        </div>
      </div>

      {loading ? (
        <LoadingBlock label="正在载入规则集版本" />
      ) : (
        <div className="rule-version-layout">
          <section className="rule-version-list">
            <header>
              <div><span className="eyebrow">VERSION HISTORY</span><h2>版本历史</h2></div>
              <span>{versions.length}</span>
            </header>
            {versions.map((version) => (
              <button
                type="button"
                key={version.id}
                className={`rule-version-row ${selectedVersion?.id === version.id ? "selected" : ""}`}
                onClick={() => openVersion(version)}
              >
                <span className={`version-seal status-${version.status.toLowerCase()}`}>v{version.version_no}</span>
                <span>
                  <strong>{version.name}</strong>
                  <small>{version.rule_count} 条规则 · {version.status === "PUBLISHED" ? "生产中" : version.status === "ARCHIVED" ? "已归档" : "可编辑草稿"}</small>
                </span>
                <span className={`version-status status-${version.status.toLowerCase()}`}>{version.status}</span>
                <ChevronRight size={15} />
              </button>
            ))}
          </section>
          <section className="rule-version-detail">
            {!selectedVersion ? (
              <EmptyState
                icon={TestTube2}
                title="选择一个规则集版本"
                description="查看版本内容、执行历史合同模拟，或创建新的发布候选。"
              />
            ) : (
              <>
                <header className="rule-detail-head">
                  <div>
                    <span className="eyebrow">{selectedVersion.status} · v{selectedVersion.version_no}</span>
                    <h2>{selectedVersion.name}</h2>
                    <p>{selectedVersion.notes || "未填写版本说明"}</p>
                  </div>
                  <span className={`version-status status-${selectedVersion.status.toLowerCase()}`}>{selectedVersion.status}</span>
                </header>
                {["DRAFT", "TESTING"].includes(selectedVersion.status) ? (
                  <>
                    <div className="rule-json-editor">
                      <div>
                        <span>规则快照 JSON</span>
                        <button type="button" onClick={() => setRulesText(JSON.stringify(selectedVersion.rules || [], null, 2))}>
                          载入可编辑内容
                        </button>
                      </div>
                      {rulesText ? (
                        <textarea value={rulesText} onChange={(event) => setRulesText(event.target.value)} spellCheck={false} />
                      ) : (
                        <div className="rule-json-placeholder">
                          <FileJson size={25} />
                          <span>{selectedVersion.rule_count} 条规则已保存。载入后可调整级别、建议和检查器配置。</span>
                          <button type="button" className="button button-secondary" onClick={() => setRulesText(JSON.stringify(selectedVersion.rules || [], null, 2))}>
                            载入规则
                          </button>
                        </div>
                      )}
                    </div>
                    {error && <div className="form-error"><AlertTriangle size={16} />{error}</div>}
                    <div className="rule-action-bar">
                      {rulesText && (
                        <button type="button" className="button button-secondary" onClick={saveDraft} disabled={Boolean(busy)}>
                          {busy === "save" ? <LoaderCircle size={16} className="spin" /> : <Save size={16} />}
                          保存草稿
                        </button>
                      )}
                      <button type="button" className="button button-secondary" onClick={runSimulation} disabled={Boolean(busy)}>
                        {busy === "simulate" ? <LoaderCircle size={16} className="spin" /> : <PlayCircle size={16} />}
                        模拟历史合同
                      </button>
                      <button
                        type="button"
                        className="button button-primary"
                        onClick={publishDraft}
                        disabled={Boolean(busy) || !simulation}
                        title={!simulation ? "发布前必须先运行历史合同模拟" : "发布该规则集版本"}
                      >
                        {busy === "publish" ? <LoaderCircle size={16} className="spin" /> : <ShieldCheck size={16} />}
                        发布版本
                      </button>
                    </div>
                  </>
                ) : (
                  <div className="immutable-note">
                    <ShieldCheck size={17} />
                    <span>{selectedVersion.status === "PUBLISHED" ? "该版本正在生产使用，内容不可直接修改。" : "已归档版本保留为历史快照。"}</span>
                  </div>
                )}
                {simulation && (
                  <div className="simulation-result">
                    <header><TestTube2 size={16} /><strong>历史合同模拟结果</strong><span>{simulation.summary.contracts_checked} 份</span></header>
                    <div>
                      <span><b>{simulation.summary.new_findings}</b> 新增命中</span>
                      <span><b>{simulation.summary.resolved_findings}</b> 解除命中</span>
                      <span><b>{simulation.summary.severity_changes}</b> 级别变化</span>
                    </div>
                  </div>
                )}
              </>
            )}
          </section>
        </div>
      )}

      <Modal open={createOpen} onClose={() => setCreateOpen(false)} title="创建规则集草稿" eyebrow={`${TYPE_LABELS[type]} · DRAFT`}>
        <form className="dialog-form" onSubmit={createDraft}>
          <p className="dialog-description">草稿基于当前生产版本创建，不影响正在处理的合同。发布前必须运行历史合同模拟。</p>
          <label className="form-field"><span>版本名称</span><input value={draftName} onChange={(event) => setDraftName(event.target.value)} placeholder="例如：2026 Q4 风险阈值调整" required /></label>
          <label className="form-field"><span>变更说明</span><textarea rows={4} value={draftNotes} onChange={(event) => setDraftNotes(event.target.value)} placeholder="说明本次规则调整的依据和预期影响" /></label>
          {error && <div className="form-error"><AlertTriangle size={16} />{error}</div>}
          <div className="dialog-actions">
            <button type="button" className="button button-ghost" onClick={() => setCreateOpen(false)}>取消</button>
            <button type="submit" className="button button-primary" disabled={busy === "create"}>
              {busy === "create" ? <LoaderCircle size={16} className="spin" /> : <Plus size={16} />} 创建草稿
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
