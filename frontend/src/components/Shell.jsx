import { useEffect, useRef, useState } from "react";
import {
  Activity,
  BookOpenCheck,
  Check,
  ChevronDown,
  ClipboardCheck,
  FileSearch,
  History,
  LayoutDashboard,
  Menu,
  Scale,
  Settings2,
} from "lucide-react";
import { ROLE_LABELS } from "../lib/format";
import { Avatar } from "./UI";

const MAIN_ITEMS = [
  { id: "dashboard", label: "合同总览", icon: LayoutDashboard },
  { id: "queue", label: "审阅队列", icon: ClipboardCheck },
];

const ADMIN_ITEMS = [
  { id: "rules", label: "规则配置", icon: Settings2 },
  { id: "audit", label: "审计日志", icon: History },
  { id: "evaluation", label: "离线评测", icon: Activity },
];

export function Sidebar({
  section,
  onNavigate,
  currentUser,
  queueCount,
  mobileOpen,
  onClose,
}) {
  const isAdmin = currentUser?.role === "admin";
  return (
    <>
      {mobileOpen && <button className="sidebar-scrim" type="button" onClick={onClose} aria-label="关闭导航" />}
      <aside className={`sidebar ${mobileOpen ? "sidebar-open" : ""}`}>
        <div className="brand">
          <span className="brand-mark"><Scale size={22} strokeWidth={1.7} /></span>
          <div>
            <strong>契约镜</strong>
            <small>CONTRACT REVIEW</small>
          </div>
        </div>

        <div className="sidebar-context">
          <span className="context-kicker">企业合同工作区</span>
          <span className="context-name">上海启明科技</span>
          <span className="context-rule" />
        </div>

        <nav className="sidebar-nav" aria-label="主导航">
          <span className="nav-label">工作台</span>
          {MAIN_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = section === item.id;
            return (
              <button
                key={item.id}
                type="button"
                className={`nav-item ${active ? "active" : ""}`}
                onClick={() => {
                  onNavigate(item.id);
                  onClose();
                }}
              >
                <Icon size={18} />
                <span>{item.label}</span>
                {item.id === "queue" && queueCount > 0 && <b>{queueCount}</b>}
              </button>
            );
          })}
          {isAdmin && (
            <>
              <span className="nav-label nav-label-spaced">治理</span>
              {ADMIN_ITEMS.map((item) => {
                const Icon = item.icon;
                return (
                  <button
                    key={item.id}
                    type="button"
                    className={`nav-item ${section === item.id ? "active" : ""}`}
                    onClick={() => {
                      onNavigate(item.id);
                      onClose();
                    }}
                  >
                    <Icon size={18} />
                    <span>{item.label}</span>
                  </button>
                );
              })}
            </>
          )}
        </nav>

        <div className="sidebar-note">
          <FileSearch size={18} />
          <div>
            <strong>辅助审阅</strong>
            <span>系统不自动批准合同，也不覆盖原始文件。</span>
          </div>
        </div>

        <div className="sidebar-user">
          <Avatar user={currentUser} />
          <div>
            <strong>{currentUser?.name || "载入中"}</strong>
            <span>{ROLE_LABELS[currentUser?.role] || "—"}</span>
          </div>
          <BookOpenCheck size={17} className="sidebar-user-mark" />
        </div>
      </aside>
    </>
  );
}

export function TopBar({ currentUser, users, onUserChange, onToggleMenu }) {
  return (
    <header className="topbar">
      <div className="topbar-left">
        <button type="button" className="mobile-menu-button" onClick={onToggleMenu} aria-label="打开导航">
          <Menu size={20} />
        </button>
        <div className="topbar-copy">
          <span className="live-mark"><i /> LOCAL WORKSPACE</span>
          <span className="topbar-date">
            {new Intl.DateTimeFormat("zh-CN", {
              month: "long",
              day: "numeric",
              weekday: "short",
            }).format(new Date())}
          </span>
        </div>
      </div>
      <IdentitySwitcher
        currentUser={currentUser}
        users={users}
        onUserChange={onUserChange}
      />
    </header>
  );
}

function IdentitySwitcher({ currentUser, users, onUserChange }) {
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(0);
  const triggerRef = useRef(null);
  const rootRef = useRef(null);
  const optionRefs = useRef([]);

  useEffect(() => {
    const selectedIndex = users.findIndex((user) => user.id === currentUser?.id);
    setActiveIndex(selectedIndex >= 0 ? selectedIndex : 0);
  }, [currentUser?.id, users]);

  useEffect(() => {
    if (!open) return undefined;
    const closeOnOutsideClick = (event) => {
      if (!rootRef.current?.contains(event.target)) setOpen(false);
    };
    document.addEventListener("mousedown", closeOnOutsideClick);
    return () => document.removeEventListener("mousedown", closeOnOutsideClick);
  }, [open]);

  useEffect(() => {
    if (open) optionRefs.current[activeIndex]?.focus();
  }, [activeIndex, open]);

  function openMenu() {
    const selectedIndex = users.findIndex((user) => user.id === currentUser?.id);
    setActiveIndex(selectedIndex >= 0 ? selectedIndex : 0);
    setOpen(true);
  }

  function closeMenu({ restoreFocus = false } = {}) {
    setOpen(false);
    if (restoreFocus) triggerRef.current?.focus();
  }

  function selectUser(user) {
    closeMenu({ restoreFocus: true });
    if (user.id !== currentUser?.id) onUserChange(user.id);
  }

  function handleMenuKeyDown(event) {
    if (event.key === "Escape") {
      event.preventDefault();
      closeMenu({ restoreFocus: true });
      return;
    }
    if (event.key === "Tab") {
      setOpen(false);
      return;
    }
    if (!["ArrowDown", "ArrowUp", "Home", "End", "Enter", " "].includes(event.key)) return;
    event.preventDefault();
    if (event.key === "Enter" || event.key === " ") {
      const user = users[activeIndex];
      if (user) selectUser(user);
      return;
    }
    let nextIndex = activeIndex;
    if (event.key === "ArrowDown") nextIndex = (activeIndex + 1) % users.length;
    if (event.key === "ArrowUp") nextIndex = (activeIndex - 1 + users.length) % users.length;
    if (event.key === "Home") nextIndex = 0;
    if (event.key === "End") nextIndex = users.length - 1;
    setActiveIndex(nextIndex);
  }

  return (
    <div className="role-switcher" ref={rootRef}>
      <button
        ref={triggerRef}
        type="button"
        className={`role-switcher-trigger ${open ? "open" : ""}`}
        onClick={() => (open ? closeMenu() : openMenu())}
        onKeyDown={(event) => {
          if (event.key === "ArrowDown" || event.key === "ArrowUp") {
            event.preventDefault();
            openMenu();
          }
        }}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={`当前身份 ${currentUser?.name || ""}，切换用户`}
      >
        <Avatar user={currentUser} size="sm" />
        <span className="role-switcher-copy">
          <small>当前身份</small>
          <strong>{currentUser?.name || "载入中"}<i>·</i>{ROLE_LABELS[currentUser?.role] || "—"}</strong>
        </span>
        <ChevronDown size={15} className="role-switcher-chevron" />
      </button>

      {open && (
        <div className="identity-menu" role="menu" aria-label="切换当前身份" onKeyDown={handleMenuKeyDown}>
          <div className="identity-menu-head">
            <div>
              <span className="eyebrow">IDENTITY</span>
              <strong>切换工作身份</strong>
            </div>
            <span>{users.length} 个身份</span>
          </div>
          <div className="identity-options">
            {users.map((user, index) => {
              const selected = user.id === currentUser?.id;
              return (
                <button
                  key={user.id}
                  ref={(node) => {
                    optionRefs.current[index] = node;
                  }}
                  type="button"
                  role="menuitemradio"
                  aria-checked={selected}
                  tabIndex={activeIndex === index ? 0 : -1}
                  className={`identity-option ${selected ? "selected" : ""}`}
                  data-user-id={user.id}
                  onFocus={() => setActiveIndex(index)}
                  onClick={() => selectUser(user)}
                >
                  <Avatar user={user} />
                  <span className="identity-option-copy">
                    <strong>{user.name}</strong>
                    <small>{user.title}</small>
                  </span>
                  <span className={`identity-role role-${user.role}`}>{ROLE_LABELS[user.role]}</span>
                  <span className="identity-check" aria-hidden="true">
                    {selected && <Check size={15} strokeWidth={2.4} />}
                  </span>
                </button>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
