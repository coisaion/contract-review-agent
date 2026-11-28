import { useEffect, useRef, useState } from "react";
import {
  Activity,
  Bell,
  CheckCheck,
  ChevronDown,
  ClipboardCheck,
  Clock3,
  Github,
  GitBranch,
  History,
  KeyRound,
  LayoutDashboard,
  Laptop,
  LogOut,
  Menu,
  Moon,
  Scale,
  Settings2,
  Sun,
  X,
} from "lucide-react";
import { formatRelative, ROLE_LABELS } from "../lib/format";
import { ROLE_ADMIN, ROLE_LEGAL_LEAD } from "../lib/roles";
import { Avatar } from "./UI";

const MAIN_ITEMS = [
  { id: "dashboard", label: "合同总览", icon: LayoutDashboard },
  { id: "queue", label: "审阅队列", icon: ClipboardCheck },
];

function navItemsFor(user) {
  const items = [...MAIN_ITEMS];
  if (user?.role === ROLE_ADMIN) {
    items.push(
      { id: "rules", label: "规则配置", icon: Settings2 },
      { id: "approval-templates", label: "审批流程", icon: GitBranch },
      { id: "audit", label: "审计日志", icon: History },
      { id: "evaluation", label: "离线评测", icon: Activity },
    );
  } else if (user?.role === ROLE_LEGAL_LEAD) {
    items.push({ id: "audit", label: "审计日志", icon: History });
  }
  return items;
}

function Brand() {
  return (
    <button type="button" className="mineru-brand" onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })}>
      <span className="mineru-brand-mark"><Scale size={20} strokeWidth={2} /></span>
      <span>契约镜</span>
    </button>
  );
}

export function TopBar({
  section,
  onNavigate,
  currentUser,
  queueCount = 0,
  notifications = [],
  unreadCount = 0,
  onToggleMenu,
  onLogout,
  onChangePassword,
  onOpenSessions,
  onNotificationRead,
  onMarkAllNotificationsRead,
  onOpenContract,
  theme = "light",
  onToggleTheme,
}) {
  const navItems = navItemsFor(currentUser);
  return (
    <header className="mineru-topbar">
      <div className="mineru-nav-shell">
        <div className="mineru-nav-left">
          <Brand />
          <nav className="mineru-desktop-nav" aria-label="主导航">
            {navItems.map((item) => (
              <button
                key={item.id}
                type="button"
                className={section === item.id ? "active" : ""}
                onClick={() => onNavigate(item.id)}
              >
                {item.label}
                {item.id === "queue" && queueCount > 0 && <span>{queueCount}</span>}
              </button>
            ))}
          </nav>
        </div>
        <div className="mineru-nav-actions">
          <ThemeToggle theme={theme} onToggle={onToggleTheme} />
          <GitHubLink />
          <NotificationMenu
            notifications={notifications}
            unreadCount={unreadCount}
            onRead={onNotificationRead}
            onReadAll={onMarkAllNotificationsRead}
            onOpenContract={onOpenContract}
          />
          <AccountMenu
            currentUser={currentUser}
            onLogout={onLogout}
            onChangePassword={onChangePassword}
            onOpenSessions={onOpenSessions}
          />
          <button type="button" className="mineru-mobile-menu" onClick={onToggleMenu} aria-label="打开导航">
            <Menu size={19} />
          </button>
        </div>
      </div>
    </header>
  );
}

export function ThemeToggle({ theme, onToggle }) {
  const dark = theme === "dark";
  return (
    <button
      type="button"
      className="mineru-icon-action mineru-theme-toggle"
      onClick={onToggle}
      aria-label={dark ? "切换到亮色模式" : "切换到暗色模式"}
      title={dark ? "切换到亮色模式" : "切换到暗色模式"}
    >
      {dark ? <Sun size={18} /> : <Moon size={18} />}
    </button>
  );
}

export function GitHubLink() {
  return (
    <a
      className="mineru-icon-action mineru-github-link"
      href="https://github.com/coisaion/contract-review-agent"
      target="_blank"
      rel="noreferrer"
      aria-label="打开 GitHub 仓库"
      title="GitHub 仓库"
    >
      <Github size={18} />
    </a>
  );
}

export function Sidebar({
  section,
  onNavigate,
  currentUser,
  queueCount,
  mobileOpen,
  onClose,
}) {
  useEffect(() => {
    if (!mobileOpen) return undefined;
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
  }, [mobileOpen, onClose]);

  if (!mobileOpen) return null;
  const navItems = navItemsFor(currentUser);
  return (
    <div className="mineru-mobile-layer">
      <button type="button" className="mineru-mobile-scrim" onClick={onClose} aria-label="关闭导航" />
      <aside className="mineru-mobile-nav">
        <div className="mineru-mobile-nav-head">
          <Brand />
          <button type="button" onClick={onClose} aria-label="关闭导航"><X size={20} /></button>
        </div>
        <div className="mineru-mobile-user">
          <Avatar user={currentUser} />
          <div>
            <strong>{currentUser?.name}</strong>
            <span>{ROLE_LABELS[currentUser?.role]}</span>
          </div>
        </div>
        <nav>
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <button
                key={item.id}
                type="button"
                className={section === item.id ? "active" : ""}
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
        </nav>
        <p className="mineru-mobile-note">合同审阅结果仅用于辅助判断，不替代律师，不自动批准合同。</p>
      </aside>
    </div>
  );
}

function AccountMenu({ currentUser, onLogout, onChangePassword, onOpenSessions }) {
  const [open, setOpen] = useState(false);
  const rootRef = useRef(null);

  useEffect(() => {
    if (!open) return undefined;
    const close = (event) => {
      if (!rootRef.current?.contains(event.target)) setOpen(false);
    };
    const handleKeyDown = (event) => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [open]);

  return (
    <div className="mineru-account" ref={rootRef}>
      <button
        type="button"
        className={`mineru-account-trigger ${open ? "open" : ""}`}
        onClick={() => setOpen((value) => !value)}
        aria-label={`账户 ${currentUser?.name || ""}`}
        aria-expanded={open}
        aria-haspopup="menu"
      >
        <Avatar user={currentUser} size="sm" />
        <span>
          <small>{ROLE_LABELS[currentUser?.role]}</small>
          <strong>{currentUser?.name}</strong>
        </span>
        <ChevronDown size={14} />
      </button>
      {open && (
        <div className="mineru-account-menu" role="menu">
          <header>
            <Avatar user={currentUser} />
            <div>
              <strong>{currentUser?.name}</strong>
              <span>{currentUser?.email}</span>
            </div>
          </header>
          <button type="button" onClick={() => { setOpen(false); onChangePassword(); }}>
            <KeyRound size={16} /><span>修改密码</span>
          </button>
          <button type="button" onClick={() => { setOpen(false); onOpenSessions(); }}>
            <Laptop size={16} /><span>登录设备</span>
          </button>
          <button type="button" className="danger" onClick={onLogout}>
            <LogOut size={16} /><span>退出登录</span>
          </button>
        </div>
      )}
    </div>
  );
}

function NotificationMenu({
  notifications,
  unreadCount,
  onRead,
  onReadAll,
  onOpenContract,
}) {
  const [open, setOpen] = useState(false);
  const rootRef = useRef(null);

  useEffect(() => {
    if (!open) return undefined;
    const close = (event) => {
      if (!rootRef.current?.contains(event.target)) setOpen(false);
    };
    const handleKeyDown = (event) => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [open]);

  return (
    <div className="mineru-notifications" ref={rootRef}>
      <button
        type="button"
        className={`mineru-notification-trigger ${open ? "open" : ""}`}
        onClick={() => setOpen((value) => !value)}
        aria-label={`通知，${unreadCount} 条未读`}
        aria-expanded={open}
      >
        <Bell size={18} />
        {unreadCount > 0 && <span>{unreadCount > 99 ? "99+" : unreadCount}</span>}
      </button>
      {open && (
        <div className="mineru-notification-panel">
          <header>
            <div><span>通知与待办</span><small>NOTIFICATIONS</small></div>
            {unreadCount > 0 && (
              <button type="button" onClick={onReadAll}><CheckCheck size={14} />全部已读</button>
            )}
          </header>
          <div className="mineru-notification-list">
            {notifications.length === 0 ? (
              <div className="mineru-notification-empty"><Bell size={20} />暂无通知</div>
            ) : notifications.map((item) => (
              <button
                type="button"
                key={item.id}
                className={`mineru-notification-item ${item.read ? "read" : "unread"}`}
                onClick={() => {
                  if (!item.read) onRead(item.id);
                  if (item.contract_id) {
                    onOpenContract(item.contract_id);
                    setOpen(false);
                  }
                }}
              >
                <i />
                <span>
                  <strong>{item.title}</strong>
                  <p>{item.message}</p>
                  <small><Clock3 size={11} />{formatRelative(item.created_at)}</small>
                </span>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
