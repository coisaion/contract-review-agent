import { useMemo, useState } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowDownRight,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  CircleOff,
  FileJson,
  Filter,
  History,
  LoaderCircle,
  Play,
  Search,
  Settings2,
  ShieldCheck,
} from "lucide-react";
import {
  ACTION_LABELS,
  RISK_LABELS,
  TYPE_LABELS,
  formatDate,
  formatRelative,
} from "../lib/format";
import { Avatar, EmptyState, LoadingBlock, Modal, SeverityBadge, TypeBadge } from "./UI";

const TYPE_ORDER = ["NDA", "PROCUREMENT", "SERVICE"];
const SEVERITY_ORDER = { HIGH: 0, MEDIUM: 1, LOW: 2 };

export function RulesPanel({ rules, loading, onRuleUpdate }) {
  const [type, setType] = useState("NDA");
  const [query, setQuery] = useState("");
  const [editing, setEditing] = useState(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const visibleRules = useMemo(() => {
    return rules
      .filter((rule) => rule.contract_type === type)
      .filter((rule) => {
        const term = query.trim().toLowerCase();
        if (!term) return true;
        return [rule.name, rule.code, rule.category].some((item) => item.toLowerCase().includes(term));
      })
      .sort((a, b) => (a.sort_order || 0) - (b.sort_order || 0));
  }, [query, rules, type]);

  async function saveRule(event) {
    event.preventDefault();
    setSaving(true);
    setError("");
    try {
      let config;
      try {
        config = JSON.parse(editing.configText);
      } catch {
        throw new Error("规则配置必须是有效 JSON。");
      }
      await onRuleUpdate(editing.id, {
        name: editing.name,
        severity: editing.severity,
        description: editing.description,
        suggestion: editing.suggestion,
        approver_role: editing.approver_role,
        active: editing.active,
        config,
        sort_order: Number(editing.sort_order),
      });
      setEditing(null);
    } catch (err) {
      setError(err.message || "规则保存失败。");
    } finally {
      setSaving(false);
    }
  }

  function beginEdit(rule) {
    setEditing({
      ...rule,
      configText: JSON.stringify(rule.config, null, 2),
    });
    setError("");
  }

  return (
    <div className="admin-page page-enter">
      <section className="page-command">
        <div>
          <span className="eyebrow">RULE GOVERNANCE</span>
          <h1>规则配置</h1>
          <p>规则变更即时影响后续审阅，已有版本继续保留当时的检查结果。</p>
        </div>
        <div className="rule-health">
          <ShieldCheck size={18} />
          <span><strong>{rules.filter((item) => item.active).length}</strong> 条启用</span>
          <span><strong>{rules.filter((item) => !item.active).length}</strong> 条停用</span>
        </div>
      </section>

      <div className="admin-toolbar">
        <div className="segmented-control">
          {TYPE_ORDER.map((item) => (
            <button
              type="button"
              key={item}
              className={type === item ? "active" : ""}
              onClick={() => setType(item)}
            >
              {TYPE_LABELS[item]}
              <span>{rules.filter((rule) => rule.contract_type === item).length}</span>
            </button>
          ))}
        </div>
        <div className="search-field">
          <Search size={16} />
          <input
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="搜索规则名称或编码"
            aria-label="搜索规则"
          />
        </div>
      </div>

      {loading ? (
        <LoadingBlock label="正在载入规则库" />
      ) : visibleRules.length === 0 ? (
        <EmptyState icon={Settings2} title="没有匹配的规则" />
      ) : (
        <div className="rules-table">
          <div className="rules-head">
            <span>规则</span>
            <span>分类</span>
            <span>严重级别</span>
            <span>审批角色</span>
            <span>状态</span>
            <span />
          </div>
          {visibleRules.map((rule) => (
            <button type="button" className="rule-row" key={rule.id} onClick={() => beginEdit(rule)}>
              <span className="rule-name-cell">
                <strong>{rule.name}</strong>
                <small>{rule.code} · {rule.description}</small>
              </span>
              <span>{rule.category}</span>
              <span><SeverityBadge severity={rule.severity} /></span>
              <span>{rule.approver_role}</span>
              <span className={rule.active ? "rule-active" : "rule-inactive"}>
                {rule.active ? <CheckCircle2 size={14} /> : <CircleOff size={14} />}
                {rule.active ? "启用" : "停用"}
              </span>
              <span><ChevronRight size={16} /></span>
            </button>
          ))}
        </div>
      )}

      <Modal
        open={Boolean(editing)}
        onClose={saving ? () => {} : () => setEditing(null)}
        title={editing?.name || "编辑规则"}
        eyebrow={editing?.code}
        width="wide"
      >
        {editing && (
          <form className="dialog-form rule-form" onSubmit={saveRule}>
            <div className="form-grid two">
              <label className="form-field">
                <span>规则名称</span>
                <input
                  value={editing.name}
                  onChange={(event) => setEditing({ ...editing, name: event.target.value })}
                />
              </label>
              <label className="form-field">
                <span>严重级别</span>
                <select
                  value={editing.severity}
                  onChange={(event) => setEditing({ ...editing, severity: event.target.value })}
                >
                  <option value="HIGH">高风险</option>
                  <option value="MEDIUM">中风险</option>
                  <option value="LOW">低风险</option>
                </select>
              </label>
            </div>
            <label className="form-field">
              <span>规则说明</span>
              <textarea
                rows={3}
                value={editing.description}
                onChange={(event) => setEditing({ ...editing, description: event.target.value })}
              />
            </label>
            <label className="form-field">
              <span>修改建议</span>
              <textarea
                rows={3}
                value={editing.suggestion}
                onChange={(event) => setEditing({ ...editing, suggestion: event.target.value })}
              />
            </label>
            <div className="form-grid three">
              <label className="form-field">
                <span>审批角色</span>
                <input
                  value={editing.approver_role}
                  onChange={(event) => setEditing({ ...editing, approver_role: event.target.value })}
                />
              </label>
              <label className="form-field">
                <span>排序</span>
                <input
                  type="number"
                  min="0"
                  max="999"
                  value={editing.sort_order}
                  onChange={(event) => setEditing({ ...editing, sort_order: event.target.value })}
                />
              </label>
              <label className="form-field">
                <span>启用状态</span>
                <select
                  value={editing.active ? "true" : "false"}
                  onChange={(event) => setEditing({ ...editing, active: event.target.value === "true" })}
                >
                  <option value="true">启用</option>
                  <option value="false">停用</option>
                </select>
              </label>
            </div>
            <label className="form-field">
              <span>检查器配置 JSON</span>
              <textarea
                className="code-textarea"
                rows={8}
                value={editing.configText}
                onChange={(event) => setEditing({ ...editing, configText: event.target.value })}
              />
            </label>
            {error && <div className="form-error"><AlertTriangle size={16} />{error}</div>}
            <div className="dialog-actions">
              <button type="button" className="button button-ghost" onClick={() => setEditing(null)} disabled={saving}>
                取消
              </button>
              <button type="submit" className="button button-primary" disabled={saving}>
                {saving ? <LoaderCircle size={17} className="spin" /> : <Settings2 size={17} />}
                {saving ? "正在保存" : "保存规则"}
              </button>
            </div>
          </form>
        )}
      </Modal>
    </div>
  );
}

const AUDIT_ACTIONS = [
  "ALL",
  "CONTRACT_UPLOADED",
  "APPROVAL_SUBMITTED",
  "APPROVAL_APPROVED",
  "RISK_STATUS_UPDATED",
  "RULE_UPDATED",
  "EVALUATION_RUN",
];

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
        <div className="select-wrap">
          <Filter size={15} />
          <select value={action} onChange={(event) => setAction(event.target.value)}>
            {AUDIT_ACTIONS.map((item) => (
              <option value={item} key={item}>{item === "ALL" ? "全部事件" : ACTION_LABELS[item] || item}</option>
            ))}
          </select>
          <ChevronDown size={14} />
        </div>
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
          <p>使用固定合同样例检查字段抽取和风险识别，并以基线阈值阻止明显回归。</p>
        </div>
        <button type="button" className="button button-primary" onClick={run} disabled={running}>
          {running ? <LoaderCircle size={17} className="spin" /> : <Play size={17} />}
          {running ? "正在运行" : "运行基线评测"}
        </button>
      </section>

      {error && <div className="inline-error" role="alert"><AlertTriangle size={18} />{error}</div>}
      {loading ? (
        <LoadingBlock label="正在载入评测结果" />
      ) : !evaluation ? (
        <EmptyState
          icon={Activity}
          title="尚未运行评测"
          description="运行内置 baseline.json，验证当前规则与抽取器是否满足回归门槛。"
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
            <MetricCell label="案例命中" value={`${metrics.exact_case_matches}/${metrics.case_count}`} suffix="exact" />
          </section>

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
