import { useEffect } from "react";
import { createPortal } from "react-dom";
import {
  AlertTriangle,
  CheckCircle2,
  Circle,
  LoaderCircle,
  X,
} from "lucide-react";
import {
  ACTION_LABELS,
  RISK_LABELS,
  RISK_STATUS_LABELS,
  ROLE_LABELS,
  STATUS_LABELS,
  TYPE_LABELS,
} from "../lib/format";

export function Avatar({ user, size = "md" }) {
  if (!user) return <span className={`avatar avatar-${size} avatar-empty`}>?</span>;
  return (
    <span
      className={`avatar avatar-${size}`}
      style={{ "--avatar-color": user.color }}
      title={`${user.name} · ${ROLE_LABELS[user.role] || user.role}`}
    >
      {user.initials}
    </span>
  );
}

export function StatusBadge({ status }) {
  return (
    <span className={`status-badge status-${String(status).toLowerCase()}`}>
      <Circle size={7} fill="currentColor" />
      {STATUS_LABELS[status] || status}
    </span>
  );
}

export function RiskBadge({ level, score }) {
  return (
    <span className={`risk-badge risk-${String(level).toLowerCase()}`}>
      {level === "CLEAR" ? <CheckCircle2 size={13} /> : <AlertTriangle size={13} />}
      {RISK_LABELS[level] || level}
      {score != null && <b>{score}</b>}
    </span>
  );
}

export function TypeBadge({ type }) {
  return <span className={`type-badge type-${String(type).toLowerCase()}`}>{TYPE_LABELS[type] || type}</span>;
}

export function SeverityBadge({ severity }) {
  return <span className={`severity severity-${String(severity).toLowerCase()}`}>{RISK_LABELS[severity] || severity}</span>;
}

export function RiskStatusBadge({ status }) {
  return <span className={`risk-status risk-status-${String(status).toLowerCase()}`}>{RISK_STATUS_LABELS[status] || status}</span>;
}

export function ActionLabel({ action }) {
  return <>{ACTION_LABELS[action] || action}</>;
}

export function EmptyState({ icon: Icon = Circle, title, description, action }) {
  return (
    <div className="empty-state">
      <span className="empty-icon"><Icon size={24} /></span>
      <h3>{title}</h3>
      {description && <p>{description}</p>}
      {action}
    </div>
  );
}

export function LoadingBlock({ label = "正在载入" }) {
  return (
    <div className="loading-block" role="status">
      <LoaderCircle className="spin" size={20} />
      <span>{label}</span>
    </div>
  );
}

export function InlineError({ message, onRetry }) {
  return (
    <div className="inline-error" role="alert">
      <AlertTriangle size={18} />
      <span>{message}</span>
      {onRetry && <button type="button" onClick={onRetry}>重试</button>}
    </div>
  );
}

export function Modal({ open, onClose, title, eyebrow, children, width = "medium" }) {
  useEffect(() => {
    if (!open) return undefined;
    const previousOverflow = document.body.style.overflow;
    const handleKeyDown = (event) => {
      if (event.key === "Escape") onClose();
    };
    document.body.style.overflow = "hidden";
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.body.style.overflow = previousOverflow;
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [open, onClose]);

  if (!open) return null;
  return createPortal(
    <div className="modal-layer" role="presentation" onMouseDown={onClose}>
      <div
        className={`modal modal-${width}`}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        onMouseDown={(event) => event.stopPropagation()}
      >
        <header className="modal-header">
          <div>
            {eyebrow && <span className="eyebrow">{eyebrow}</span>}
            <h2>{title}</h2>
          </div>
          <button className="icon-button" type="button" onClick={onClose} aria-label="关闭" title="关闭">
            <X size={18} />
          </button>
        </header>
        {children}
      </div>
    </div>,
    document.body,
  );
}

export function Toast({ toast, onClose }) {
  if (!toast) return null;
  return (
    <div className={`toast toast-${toast.kind || "success"}`} role="status">
      {toast.kind === "error" ? <AlertTriangle size={18} /> : <CheckCircle2 size={18} />}
      <span>{toast.message}</span>
      <button type="button" onClick={onClose} aria-label="关闭提示"><X size={15} /></button>
    </div>
  );
}

export function Confidence({ value }) {
  const percent = Math.round((value || 0) * 100);
  return (
    <span className={`confidence ${percent < 60 ? "confidence-low" : ""}`} title={`抽取置信度 ${percent}%`}>
      <i style={{ width: `${percent}%` }} />
      <em>{percent}%</em>
    </span>
  );
}
