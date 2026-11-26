import {
  AlertTriangle,
  ArrowUpRight,
  CheckCircle2,
  Clock3,
  FilePlus2,
  FileSearch,
  Search,
  SlidersHorizontal,
} from "lucide-react";
import { formatAmount, formatDate, formatRelative } from "../lib/format";
import {
  Avatar,
  EmptyState,
  LoadingBlock,
  RiskBadge,
  StatusBadge,
  TypeBadge,
} from "./UI";
import { useMemo, useState } from "react";
import { isProcessingFailed, isProcessing, queueContracts } from "../lib/tasks";

const FILTERS = [
  { id: "all", label: "全部" },
  { id: "PENDING_REVIEW", label: "审阅中" },
  { id: "HIGH", label: "高风险" },
  { id: "CHANGES_REQUESTED", label: "待修订" },
  { id: "APPROVED", label: "已批准" },
];

export default function Dashboard({
  contracts,
  loading,
  queueMode,
  currentUser,
  onOpen,
  onUpload,
}) {
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("all");
  const scopedQueue = useMemo(
    () => queueContracts(contracts, currentUser),
    [contracts, currentUser],
  );

  const visible = useMemo(() => {
    let items = queueMode ? scopedQueue : contracts;
    if (filter === "HIGH") {
      items = items.filter((item) => item.risk_level === "HIGH");
    } else if (filter !== "all") {
      items = items.filter((item) => item.status === filter);
    }
    const term = query.trim().toLowerCase();
    if (term) {
      items = items.filter((item) =>
        [item.title, item.counterparty, item.owner?.name]
          .filter(Boolean)
          .some((value) => value.toLowerCase().includes(term)),
      );
    }
    return items;
  }, [contracts, filter, query, queueMode, scopedQueue]);

  const stats = useMemo(() => {
    const source = queueMode ? scopedQueue : contracts;
    const pending = source.filter((item) => item.status === "PENDING_REVIEW").length;
    const highRisk = source.filter((item) => item.risk_level === "HIGH").length;
    const approved = source.filter((item) => item.status === "APPROVED").length;
    return [
      { label: queueMode ? "队列合同" : "合同总数", value: source.length, suffix: "份", icon: FileSearch },
      {
        label: queueMode && currentUser.role === "submitter" ? "待修订" : "待审阅",
        value: queueMode && currentUser.role === "submitter" ? source.length : pending,
        suffix: "份",
        icon: Clock3,
        emphasis: source.length > 0,
      },
      { label: "高风险", value: highRisk, suffix: "份", icon: AlertTriangle, danger: highRisk > 0 },
      { label: "已批准", value: approved, suffix: "份", icon: CheckCircle2 },
    ];
  }, [contracts, currentUser.role, queueMode, scopedQueue]);

  return (
    <div className="dashboard page-enter">
      <section className="page-command">
        <div>
          <span className="eyebrow">{queueMode ? "REVIEW QUEUE" : "PORTFOLIO OVERVIEW"}</span>
          <h1>{queueMode ? "审阅队列" : "合同审阅台"}</h1>
          <p>
            {queueMode
              ? currentUser.role === "submitter"
                ? "需要修订后重新提交的合同。"
                : "等待人工审批和风险处置的合同。"
              : "集中查看合同风险、审批状态与版本记录。"}
          </p>
        </div>
        {["submitter", "admin"].includes(currentUser.role) && (
          <button type="button" className="button button-primary" onClick={onUpload}>
            <FilePlus2 size={18} />
            上传合同
          </button>
        )}
      </section>

      <section className="metric-strip" aria-label="合同摘要">
        {stats.map((item, index) => {
          const Icon = item.icon;
          return (
            <div
              className={`metric ${item.danger ? "metric-danger" : ""} ${item.emphasis ? "metric-emphasis" : ""}`}
              key={item.label}
              style={{ "--delay": `${index * 45}ms` }}
            >
              <Icon size={17} />
              <span>{item.label}</span>
              <strong>{String(item.value).padStart(2, "0")}</strong>
              <small>{item.suffix}</small>
            </div>
          );
        })}
      </section>

      <section className="portfolio">
        <div className="section-toolbar">
          <div className="filter-row" role="tablist" aria-label="合同筛选">
            {FILTERS.filter((item) => {
              if (queueMode && item.id === "PENDING_REVIEW" && currentUser.role === "submitter") return false;
              return true;
            }).map((item) => (
              <button
                key={item.id}
                type="button"
                role="tab"
                aria-selected={filter === item.id}
                className={filter === item.id ? "active" : ""}
                onClick={() => setFilter(item.id)}
              >
                {item.label}
              </button>
            ))}
          </div>
          <div className="search-field">
            <Search size={16} />
            <input
              type="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="搜索合同、相对方或提交人"
              aria-label="搜索合同"
            />
            <SlidersHorizontal size={15} />
          </div>
        </div>

        {loading ? (
          <LoadingBlock label="正在载入合同组合" />
        ) : visible.length === 0 ? (
          <EmptyState
            icon={FileSearch}
            title={queueMode ? "当前队列为空" : "没有匹配的合同"}
            description={queueMode ? "新的待办合同会出现在这里。" : "调整筛选条件，或上传一份新合同。"}
            action={
              !queueMode && currentUser.role !== "legal" ? (
                <button type="button" className="button button-secondary" onClick={onUpload}>
                  上传第一份合同
                </button>
              ) : null
            }
          />
        ) : (
          <div className="contract-list">
            <div className="contract-list-head">
              <span>合同</span>
              <span>风险</span>
              <span>状态</span>
              <span>金额</span>
              <span>负责人</span>
              <span>最近更新</span>
              <span aria-hidden="true" />
            </div>
            {visible.map((contract, index) => (
              <button
                type="button"
                className={`contract-row ${isProcessing(contract) ? "processing-active" : ""} ${isProcessingFailed(contract) ? "processing-failed" : ""}`}
                key={contract.id}
                onClick={() => onOpen(contract.id)}
                style={{ "--delay": `${Math.min(index, 8) * 35}ms` }}
              >
                <span className="contract-main">
                  <span className={`document-tab type-${contract.contract_type.toLowerCase()}`}>
                    {contract.contract_type === "NDA" ? "NDA" : contract.contract_type === "SERVICE" ? "SVC" : "PO"}
                  </span>
                  <span>
                    <strong>{contract.title}</strong>
                    <small>
                      {contract.counterparty || "相对方未识别"} · v{contract.latest_version_no} · {contract.page_count} 页
                      {contract.current_step_role && ` · 当前：${{ legal: "法务", finance: "财务", legal_lead: "法务主管" }[contract.current_step_role] || contract.current_step_role}审批`}
                    </small>
                  </span>
                </span>
                <span><RiskBadge level={contract.risk_level} score={contract.risk_score} /></span>
                <span>
                  {isProcessingFailed(contract) ? (
                    <span className="processing-state failed"><AlertTriangle size={12} />处理失败</span>
                  ) : isProcessing(contract) ? (
                    <span className="processing-state active"><Clock3 size={12} />处理中</span>
                  ) : (
                    <StatusBadge status={contract.status} />
                  )}
                </span>
                <span className="amount-cell">{formatAmount(contract.amount, contract.currency)}</span>
                <span className="owner-cell">
                  <Avatar user={contract.owner} size="sm" />
                  <span>{contract.owner?.name}</span>
                </span>
                <span className="updated-cell">{formatRelative(contract.updated_at)}</span>
                <span className="row-action"><ArrowUpRight size={17} /></span>
              </button>
            ))}
          </div>
        )}
      </section>

      <footer className="dashboard-footer">
        <span>最近载入 {formatDate(new Date().toISOString(), true)}</span>
        <span><TypeBadge type="NDA" /> <TypeBadge type="PROCUREMENT" /> <TypeBadge type="SERVICE" /></span>
      </footer>
    </div>
  );
}
