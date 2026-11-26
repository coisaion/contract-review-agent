import { useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Eye,
  EyeOff,
  KeyRound,
  LoaderCircle,
  LockKeyhole,
  Mail,
  Scale,
  ShieldCheck,
} from "lucide-react";
import { Modal } from "./UI";
import { GitHubLink, ThemeToggle } from "./Shell";

const DEMO_ACCOUNTS = [
  { label: "提交人", email: "submitter@example.local" },
  { label: "法务", email: "legal@example.local" },
  { label: "法务主管", email: "lead@example.local" },
  { label: "财务", email: "finance@example.local" },
  { label: "管理员", email: "admin@example.local" },
];

export function LoginScreen({ onLogin, bootError, theme, onToggleTheme }) {
  const [email, setEmail] = useState("submitter@example.local");
  const [password, setPassword] = useState("Demo123!");
  const [showPassword, setShowPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await onLogin(email.trim(), password);
    } catch (err) {
      setError(err.message || "登录失败，请检查邮箱和密码。");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="login-screen">
      <div className="login-corner-actions">
        <ThemeToggle theme={theme} onToggle={onToggleTheme} />
        <GitHubLink />
      </div>
      <section className="login-brand-panel">
        <div className="login-brand">
          <span className="brand-mark"><Scale size={23} strokeWidth={1.7} /></span>
          <div><strong>契约镜</strong><small>CONTRACT REVIEW</small></div>
        </div>
        <div className="login-pitch">
          <span className="eyebrow">PRIVATE LEGAL WORKSPACE</span>
          <h1>把合同风险<br />留在可追溯的<br />审批链路里。</h1>
          <p>解析、规则检查、法务指派、多级审批、版本对比与报告导出，全部在本地安全会话内完成。</p>
        </div>
        <div className="login-assurances">
          <span><ShieldCheck size={16} />HttpOnly 会话</span>
          <span><LockKeyhole size={16} />服务端权限校验</span>
          <span><CheckCircle2 size={16} />完整审计记录</span>
        </div>
        <div className="login-grid-mark" aria-hidden="true" />
      </section>

      <section className="login-form-panel">
        <div className="login-form-wrap">
          <span className="eyebrow">SECURE SIGN IN</span>
          <h2>登录审阅工作台</h2>
          <p className="login-subtitle">使用企业账户进入合同审批与规则治理空间。</p>
          {bootError && <div className="form-error"><AlertTriangle size={16} />{bootError}</div>}
          <form className="login-form" onSubmit={submit}>
            <label className="login-field">
              <span>登录邮箱</span>
              <div><Mail size={16} /><input type="email" value={email} onChange={(event) => setEmail(event.target.value)} autoComplete="username" required /></div>
            </label>
            <label className="login-field">
              <span>密码</span>
              <div>
                <LockKeyhole size={16} />
                <input
                  type={showPassword ? "text" : "password"}
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  autoComplete="current-password"
                  required
                />
                <button type="button" onClick={() => setShowPassword((value) => !value)} aria-label={showPassword ? "隐藏密码" : "显示密码"}>
                  {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
            </label>
            {error && <div className="form-error"><AlertTriangle size={16} />{error}</div>}
            <button className="login-submit" type="submit" disabled={busy}>
              {busy ? <LoaderCircle size={18} className="spin" /> : <ArrowRight size={18} />}
              {busy ? "正在验证身份" : "进入工作台"}
            </button>
          </form>
          <div className="demo-accounts">
            <span>演示账户 · 密码 Demo123!</span>
            <div>
              {DEMO_ACCOUNTS.map((account) => (
                <button
                  type="button"
                  key={account.email}
                  className={email === account.email ? "active" : ""}
                  onClick={() => { setEmail(account.email); setPassword("Demo123!"); }}
                >
                  {account.label}
                </button>
              ))}
            </div>
          </div>
          <p className="login-security-note">
            <KeyRound size={13} /> 会话 Cookie 不可由页面脚本读取，审批权限在服务端强制执行。
          </p>
        </div>
      </section>
    </main>
  );
}

export function ChangePasswordDialog({ open, onClose, onSubmit }) {
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event) {
    event.preventDefault();
    if (newPassword !== confirmPassword) {
      setError("两次输入的新密码不一致。");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await onSubmit(currentPassword, newPassword);
      onClose();
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
    } catch (err) {
      setError(err.message || "密码修改失败。");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal open={open} onClose={busy ? () => {} : onClose} title="修改密码" eyebrow="ACCOUNT SECURITY">
      <form className="dialog-form" onSubmit={submit}>
        <p className="dialog-description">修改成功后，当前账户的所有活动会话会立即失效，需要重新登录。</p>
        <label className="form-field"><span>当前密码</span><input type="password" value={currentPassword} onChange={(event) => setCurrentPassword(event.target.value)} autoComplete="current-password" required /></label>
        <label className="form-field"><span>新密码</span><input type="password" minLength={8} value={newPassword} onChange={(event) => setNewPassword(event.target.value)} autoComplete="new-password" required /></label>
        <label className="form-field"><span>确认新密码</span><input type="password" minLength={8} value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} autoComplete="new-password" required /></label>
        {error && <div className="form-error"><AlertTriangle size={16} />{error}</div>}
        <div className="dialog-actions">
          <button type="button" className="button button-ghost" onClick={onClose} disabled={busy}>取消</button>
          <button type="submit" className="button button-primary" disabled={busy}>
            {busy ? <LoaderCircle size={17} className="spin" /> : <KeyRound size={17} />}
            {busy ? "正在修改" : "修改密码"}
          </button>
        </div>
      </form>
    </Modal>
  );
}
