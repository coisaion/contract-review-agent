import { useEffect, useId, useRef, useState } from "react";
import { createPortal } from "react-dom";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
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

export function SelectMenu({
  value,
  onChange,
  options = [],
  placeholder = "请选择",
  disabled = false,
  required = false,
  ariaLabel,
  className = "",
  id,
}) {
  const [open, setOpen] = useState(false);
  const [openUp, setOpenUp] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);
  const rootRef = useRef(null);
  const triggerRef = useRef(null);
  const optionRefs = useRef([]);
  const menuId = useId();
  const selectedIndex = options.findIndex(
    (option) => String(option.value) === String(value),
  );
  const selected = selectedIndex >= 0 ? options[selectedIndex] : null;
  const firstEnabledIndex = options.findIndex((option) => !option.disabled);

  useEffect(() => {
    if (!open) return undefined;
    const close = (event) => {
      if (!rootRef.current?.contains(event.target)) setOpen(false);
    };
    const handleKeyDown = (event) => {
      if (event.key === "Escape") {
        setOpen(false);
        triggerRef.current?.focus();
      }
    };
    document.addEventListener("pointerdown", close);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("pointerdown", close);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [open]);

  useEffect(() => {
    if (!open || activeIndex < 0) return undefined;
    const frame = window.requestAnimationFrame(() => {
      optionRefs.current[activeIndex]?.focus();
    });
    return () => window.cancelAnimationFrame(frame);
  }, [activeIndex, open]);

  function openMenu(preferredIndex) {
    if (disabled) return;
    const fallback = firstEnabledIndex >= 0 ? firstEnabledIndex : 0;
    const nextIndex = preferredIndex ?? (selectedIndex >= 0 ? selectedIndex : fallback);
    const rect = rootRef.current?.getBoundingClientRect();
    setOpenUp(Boolean(rect && window.innerHeight - rect.bottom < 280 && rect.top > 280));
    setActiveIndex(nextIndex);
    setOpen(true);
  }

  function moveActive(delta) {
    if (!options.length) return;
    let index = activeIndex;
    for (let count = 0; count < options.length; count += 1) {
      index = (index + delta + options.length) % options.length;
      if (!options[index].disabled) {
        setActiveIndex(index);
        return;
      }
    }
  }

  function choose(option) {
    if (option.disabled) return;
    onChange(option.value);
    setOpen(false);
    triggerRef.current?.focus();
  }

  function handleTriggerKeyDown(event) {
    if (disabled) return;
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (!open) {
        openMenu(
          event.key === "ArrowDown"
            ? selectedIndex >= 0 ? selectedIndex : firstEnabledIndex
            : options.length - 1,
        );
      } else {
        moveActive(event.key === "ArrowDown" ? 1 : -1);
      }
      return;
    }
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      if (open) setOpen(false);
      else openMenu();
    }
  }

  function handleOptionKeyDown(event, option) {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      moveActive(event.key === "ArrowDown" ? 1 : -1);
      return;
    }
    if (event.key === "Home" || event.key === "End") {
      event.preventDefault();
      const ordered = options.map((item, index) => ({ item, index }));
      const candidates = event.key === "Home" ? ordered : ordered.reverse();
      const target = candidates.find(({ item }) => !item.disabled);
      if (target) setActiveIndex(target.index);
      return;
    }
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      choose(option);
      return;
    }
    if (event.key === "Tab") setOpen(false);
  }

  return (
    <div
      className={`template-select ${open ? "open" : ""} ${openUp ? "open-up" : ""} ${className}`.trim()}
      ref={rootRef}
    >
      <button
        ref={triggerRef}
        id={id}
        type="button"
        className="template-select-trigger"
        onClick={() => {
          if (open) setOpen(false);
          else openMenu();
        }}
        onKeyDown={handleTriggerKeyDown}
        disabled={disabled}
        role="combobox"
        aria-label={ariaLabel || placeholder}
        aria-controls={open ? menuId : undefined}
        aria-expanded={open}
        aria-haspopup="listbox"
        aria-required={required}
      >
        <span>
          <strong>{selected?.label || placeholder}</strong>
          {selected?.hint && <small>{selected.hint}</small>}
        </span>
        <ChevronDown size={15} />
      </button>
      {open && (
        <div className="template-select-menu" id={menuId} role="listbox">
          {options.map((option, index) => {
            const active = String(option.value) === String(value);
            return (
              <button
                ref={(node) => {
                  optionRefs.current[index] = node;
                }}
                type="button"
                role="option"
                tabIndex={index === activeIndex ? 0 : -1}
                aria-selected={active}
                className={active ? "selected" : ""}
                disabled={option.disabled}
                key={`${option.value}-${option.label}`}
                onMouseEnter={() => setActiveIndex(index)}
                onKeyDown={(event) => handleOptionKeyDown(event, option)}
                onClick={() => choose(option)}
              >
                <span>
                  <strong>{option.label}</strong>
                  {option.hint && <small>{option.hint}</small>}
                </span>
                {active && <CheckCircle2 size={15} />}
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}

export function Modal({ open, onClose, title, eyebrow, children, width = "medium" }) {
  const dialogRef = useRef(null);
  const onCloseRef = useRef(onClose);

  useEffect(() => {
    onCloseRef.current = onClose;
  }, [onClose]);

  useEffect(() => {
    if (!open) return undefined;
    const previousOverflow = document.body.style.overflow;
    const previouslyFocused = document.activeElement;
    const focusableSelector = [
      "button:not([disabled])",
      "a[href]",
      "input:not([disabled])",
      "select:not([disabled])",
      "textarea:not([disabled])",
      "[tabindex]:not([tabindex='-1'])",
    ].join(",");

    const focusTimer = window.requestAnimationFrame(() => {
      const dialog = dialogRef.current;
      if (!dialog) return;
      const focusable = [...dialog.querySelectorAll(focusableSelector)]
        .filter((element) => element.offsetParent !== null);
      const preferred = focusable.find((element) =>
        ["INPUT", "TEXTAREA", "SELECT"].includes(element.tagName),
      );
      (preferred || focusable[0] || dialog).focus();
    });

    const handleKeyDown = (event) => {
      if (event.key === "Escape") {
        onCloseRef.current();
        return;
      }
      if (event.key !== "Tab" || !dialogRef.current) return;
      const focusable = [...dialogRef.current.querySelectorAll(focusableSelector)]
        .filter((element) => element.offsetParent !== null);
      if (!focusable.length) {
        event.preventDefault();
        dialogRef.current.focus();
        return;
      }
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };
    document.body.style.overflow = "hidden";
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      window.cancelAnimationFrame(focusTimer);
      document.body.style.overflow = previousOverflow;
      document.removeEventListener("keydown", handleKeyDown);
      if (previouslyFocused instanceof HTMLElement) {
        previouslyFocused.focus();
      }
    };
  }, [open]);

  if (!open) return null;
  return createPortal(
    <div className="modal-layer" role="presentation" onMouseDown={onClose}>
      <div
        ref={dialogRef}
        className={`modal modal-${width}`}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        tabIndex={-1}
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
