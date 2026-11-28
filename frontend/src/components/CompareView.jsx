import { useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  CircleDot,
  FileDiff,
} from "lucide-react";
import { api } from "../lib/api";
import { EmptyState, LoadingBlock } from "./UI";

export function CompareView({ contract }) {
  const [comparison, setComparison] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    async function load() {
      if (contract.versions.length < 2) {
        setComparison(null);
        return;
      }
      setLoading(true);
      setError("");
      try {
        const data = await api.compare(contract.id, contract.latest_version_no);
        if (active) setComparison(data);
      } catch (err) {
        if (active) setError(err.message);
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [contract.id, contract.latest_version_no, contract.versions.length]);

  if (contract.versions.length < 2) {
    return (
      <EmptyState
        icon={FileDiff}
        title="尚无历史版本"
        description="上传修订版本后，可查看字段、条款和风险变化。"
      />
    );
  }
  if (loading) return <LoadingBlock label="正在计算版本差异" />;
  if (error) return <EmptyState icon={AlertTriangle} title="版本对比失败" description={error} />;
  if (!comparison) return null;

  return (
    <div className="compare-view page-enter">
      <div className="compare-summary">
        <div className="compare-version-pair">
          <span>v{comparison.from_version}</span>
          <ArrowRight size={17} />
          <strong>v{comparison.to_version}</strong>
        </div>
        <div className="compare-counts">
          <span><b>{comparison.summary.field_changes}</b> 字段变化</span>
          <span><b>{comparison.summary.clause_modified}</b> 条款修改</span>
          <span className="resolved"><b>{comparison.summary.risk_resolved}</b> 风险解除</span>
          <span className="added"><b>{comparison.summary.risk_added}</b> 新增风险</span>
        </div>
      </div>

      <section className="compare-section">
        <div className="section-heading">
          <div>
            <span className="eyebrow">FIELD DELTA</span>
            <h2>字段变化</h2>
          </div>
          <span className="section-count">{comparison.fields.length}</span>
        </div>
        {comparison.fields.length === 0 ? (
          <p className="muted-copy">结构化字段没有变化。</p>
        ) : (
          <div className="delta-table">
            {comparison.fields.map((field) => (
              <div className="delta-row" key={field.key}>
                <strong>{field.label}</strong>
                <span className="delta-from">{field.from}</span>
                <ArrowRight size={14} />
                <span className="delta-to">{field.to}</span>
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="compare-section">
        <div className="section-heading">
          <div>
            <span className="eyebrow">RISK DELTA</span>
            <h2>风险变化</h2>
          </div>
          <span className="section-count">
            {comparison.risks.added.length + comparison.risks.resolved.length + comparison.risks.changed.length}
          </span>
        </div>
        <div className="risk-delta-grid">
          {comparison.risks.resolved.length > 0 && (
            <div className="delta-group resolved">
              <h3><CheckCircle2 size={16} />已解除</h3>
              {comparison.risks.resolved.map((risk) => (
                <p key={risk.rule_code}><strong>{risk.title}</strong><span>{risk.rule_code}</span></p>
              ))}
            </div>
          )}
          {comparison.risks.added.length > 0 && (
            <div className="delta-group added">
              <h3><AlertTriangle size={16} />新增风险</h3>
              {comparison.risks.added.map((risk) => (
                <p key={risk.rule_code}><strong>{risk.title}</strong><span>{risk.rule_code}</span></p>
              ))}
            </div>
          )}
          {comparison.risks.changed.length > 0 && (
            <div className="delta-group changed">
              <h3><CircleDot size={16} />状态变化</h3>
              {comparison.risks.changed.map((risk) => (
                <p key={risk.rule_code}>
                  <strong>{risk.title}</strong>
                  <span>{risk.from_status} → {risk.to_status}</span>
                </p>
              ))}
            </div>
          )}
          {comparison.risks.added.length + comparison.risks.resolved.length + comparison.risks.changed.length === 0 && (
            <p className="muted-copy">风险集合没有变化。</p>
          )}
        </div>
      </section>

      <section className="compare-section">
        <div className="section-heading">
          <div>
            <span className="eyebrow">CLAUSE DELTA</span>
            <h2>条款差异</h2>
          </div>
          <span className="section-count">
            {comparison.clauses.added.length +
              comparison.clauses.removed.length +
              comparison.clauses.modified.length}
          </span>
        </div>
        <div className="clause-deltas">
          {[
            ...comparison.clauses.removed.map((item) => ({ ...item, type: "removed" })),
            ...comparison.clauses.modified.map((item) => ({ ...item, type: "modified" })),
            ...comparison.clauses.added.map((item) => ({ ...item, type: "added" })),
          ].map((clause, index) => (
            <article className={`clause-delta clause-${clause.type}`} key={`${clause.type}-${clause.id}-${index}`}>
              <span className="clause-kind">
                {clause.type === "added" ? "新增" : clause.type === "removed" ? "删除" : "修改"}
              </span>
              <div>
                <strong>{clause.title}</strong>
                <small>第 {clause.page} 页</small>
                <p>{clause.new_preview || clause.preview || clause.old_preview}</p>
              </div>
            </article>
          ))}
          {comparison.full_diff && (
            <details className="raw-diff">
              <summary>查看逐行文本差异</summary>
              <pre>
                {comparison.full_diff.split("\n").map((line, index) => (
                  <span
                    key={`${index}-${line.slice(0, 8)}`}
                    className={
                      line.startsWith("+") ? "diff-add" : line.startsWith("-") ? "diff-remove" : line.startsWith("@@") ? "diff-hunk" : ""
                    }
                  >
                    {line || " "}
                    {"\n"}
                  </span>
                ))}
              </pre>
            </details>
          )}
        </div>
      </section>
    </div>
  );
}
