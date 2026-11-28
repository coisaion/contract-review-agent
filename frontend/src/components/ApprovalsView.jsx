import { useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  CalendarClock,
  CheckCircle2,
  ChevronRight,
  LoaderCircle,
  MessageSquareText,
  RotateCcw,
  XCircle,
} from "lucide-react";
import { DECISION_LABELS, formatDate } from "../lib/format";
import { ROLE_ADMIN, ROLE_FINANCE, ROLE_LEGAL } from "../lib/roles";
import { Avatar, EmptyState, Modal, SelectMenu } from "./UI";

export function ApprovalsView({ contract, currentUser, users = [], onTransfer }) {
  const [transferStep, setTransferStep] = useState(null);
  const [targetUserId, setTargetUserId] = useState("");
  const [transferNote, setTransferNote] = useState("因出差/分工调整，转交本合同审批。");
  const [transferBusy, setTransferBusy] = useState(false);
  const [transferError, setTransferError] = useState("");
  const transferCandidates = transferStep
    ? users.filter((user) => user.role === transferStep.role_required)
    : [];

  async function submitTransfer(event) {
    event.preventDefault();
    if (!targetUserId) {
      setTransferError("请选择新审批人。");
      return;
    }
    setTransferBusy(true);
    setTransferError("");
    try {
      await onTransfer(transferStep.id, targetUserId, transferNote.trim());
      setTransferStep(null);
      setTargetUserId("");
    } catch (err) {
      setTransferError(err.message || "审批转交失败。");
    } finally {
      setTransferBusy(false);
    }
  }

  return (
    <div className="approval-view page-enter">
      {contract.approval_steps?.length > 0 && (
        <section className="approval-progress">
          <div className="section-heading">
            <div>
              <span className="eyebrow">APPROVAL ROUTE</span>
              <h2>审批流程</h2>
            </div>
            <span className="section-count">{contract.approval_round}</span>
          </div>
          {Object.entries(
            contract.approval_steps.reduce((groups, step) => {
              (groups[step.round_no] ||= []).push(step);
              return groups;
            }, {}),
          )
            .sort(([left], [right]) => Number(right) - Number(left))
            .map(([round, steps]) => (
              <div className="approval-round" key={round}>
                <div className="approval-round-label">第 {round} 轮</div>
                <div className="approval-step-row">
                  {steps.map((step, index) => (
                    <div className={`approval-step step-${step.status.toLowerCase()}`} key={step.id}>
                      <span className="step-number">{index + 1}</span>
                      <span className="approval-step-copy">
                        <strong>{step.role_required === ROLE_LEGAL ? "法务审批" : step.role_required === ROLE_FINANCE ? "财务审批" : "法务主管审批"}</strong>
                        <small>{step.assignee?.name || "待分配"} · {step.status === "PENDING" ? "处理中" : step.status === "COMPLETED" ? DECISION_LABELS[step.decision] : step.status === "WAITING" ? "等待前序" : "已取消"}</small>
                        {step.due_at && <small><CalendarClock size={11} /> 截止 {formatDate(step.due_at, true)}</small>}
                        {step.delegated_from && <small>转交自 {step.delegated_from.name}</small>}
                        {step.escalated_from && <small>超时升级自 {step.escalated_from.name}</small>}
                        {step.escalation_user && !step.escalated_at && (
                          <small>超时升级：{step.escalation_user.name}{step.escalation_after_hours ? ` · ${step.escalation_after_hours}h` : ""}</small>
                        )}
                      </span>
                      {step.status === "PENDING"
                        && contract.status === "PENDING_REVIEW"
                        && (currentUser.role === ROLE_ADMIN || step.assignee?.id === currentUser.id) && (
                          <button
                            type="button"
                            className="approval-transfer-button"
                            onClick={() => {
                              setTransferStep(step);
                              setTargetUserId("");
                              setTransferError("");
                            }}
                          >
                            转交
                          </button>
                        )}
                    </div>
                  ))}
                </div>
              </div>
            ))}
        </section>
      )}
      {!contract.approvals.length ? (
        <EmptyState
          icon={MessageSquareText}
          title="尚无审批记录"
          description="提交审批并完成人工决策后，审批意见会保留在这里。"
        />
      ) : contract.approvals.map((approval) => {
        const approved = approval.decision === "APPROVED";
        const returned = approval.decision === "RETURNED";
        return (
          <article className={`approval-record ${approved ? "approved" : returned ? "returned" : "rejected"}`} key={approval.id}>
            <span className="approval-icon">
              {approved ? <CheckCircle2 size={20} /> : returned ? <RotateCcw size={20} /> : <XCircle size={20} />}
            </span>
            <div className="approval-copy">
              <header>
                <div>
                  <Avatar user={approval.reviewer} size="sm" />
                  <strong>{approval.reviewer?.name}</strong>
                  <span>{DECISION_LABELS[approval.decision]}</span>
                  <span>第 {approval.round_no} 轮</span>
                </div>
                <time>{formatDate(approval.created_at, true)}</time>
              </header>
              <p>{approval.comment}</p>
            </div>
          </article>
        );
      })}
      <Modal
        open={Boolean(transferStep)}
        onClose={transferBusy ? () => {} : () => setTransferStep(null)}
        title="转交审批步骤"
        eyebrow={`ROUND ${transferStep?.round_no || ""} · STEP ${transferStep?.step_no || ""}`}
      >
        <form className="dialog-form" onSubmit={submitTransfer}>
          <p className="dialog-description">
            仅可转交给同角色组内的有效用户。转交会通知新审批人并写入审计记录。
          </p>
          <div className="form-field">
            <span>新审批人</span>
            <SelectMenu
              value={targetUserId}
              onChange={setTargetUserId}
              options={transferCandidates.map((user) => ({
                value: user.id,
                label: user.name,
                hint: user.title,
              }))}
              placeholder="请选择新审批人"
              required
              ariaLabel="新审批人"
            />
          </div>
          <label className="form-field">
            <span>转交说明</span>
            <textarea rows={4} value={transferNote} onChange={(event) => setTransferNote(event.target.value)} minLength={2} required />
          </label>
          {transferError && <div className="form-error"><AlertTriangle size={16} />{transferError}</div>}
          <div className="dialog-actions">
            <button type="button" className="button button-ghost" onClick={() => setTransferStep(null)} disabled={transferBusy}>取消</button>
            <button type="submit" className="button button-primary" disabled={transferBusy || !targetUserId}>
              {transferBusy ? <LoaderCircle size={16} className="spin" /> : <ArrowRight size={16} />}
              确认转交
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
