import { useCallback, useEffect, useRef, useState } from "react";
import { AlertTriangle, LoaderCircle, Scale } from "lucide-react";
import { api, ApiError } from "./lib/api";
import {
  AuditPanel,
  EvaluationPanel,
  RuleGovernancePanel,
} from "./components/AdminViews";
import { ApprovalTemplatesPanel } from "./components/ApprovalTemplatesPanel";
import ContractWorkspace from "./components/ContractWorkspace";
import Dashboard from "./components/Dashboard";
import { UploadDialog } from "./components/Dialogs";
import {
  ChangePasswordDialog,
  ForgotPasswordDialog,
  LoginScreen,
  SessionsDialog,
} from "./components/AuthScreens";
import { Sidebar, TopBar } from "./components/Shell";
import { EmptyState, Toast } from "./components/UI";
import { LEAD_ROLES, ROLE_ADMIN, queueStatusForRole } from "./lib/roles";
import { isProcessing } from "./lib/tasks";

function readInitialAuthParams() {
  if (typeof window === "undefined") {
    return { resetToken: "", ssoError: "" };
  }
  const query = new URLSearchParams(window.location.search);
  const hash = new URLSearchParams(window.location.hash.replace(/^#/, ""));
  return {
    resetToken: query.get("reset_token") || hash.get("reset_token") || "",
    ssoError: query.get("sso_error") || hash.get("sso_error") || "",
  };
}

const INITIAL_AUTH_PARAMS = readInitialAuthParams();
const ROUTABLE_SECTIONS = new Set([
  "dashboard",
  "queue",
  "contract",
  "rules",
  "approval-templates",
  "audit",
  "evaluation",
]);

function readAppRoute() {
  if (typeof window === "undefined") {
    return { section: "dashboard", contractId: null };
  }
  const params = new URLSearchParams(window.location.search);
  const requested = params.get("view") || "dashboard";
  const section = ROUTABLE_SECTIONS.has(requested) ? requested : "dashboard";
  const contractId = section === "contract" ? params.get("contract") : null;
  if (section === "contract" && !contractId) {
    return { section: "dashboard", contractId: null };
  }
  return { section, contractId };
}

function writeAppRoute(section, contractId = null, { replace = false } = {}) {
  if (typeof window === "undefined") return;
  const url = new URL(window.location.href);
  if (section === "dashboard") {
    url.searchParams.delete("view");
  } else {
    url.searchParams.set("view", section);
  }
  if (section === "contract" && contractId) {
    url.searchParams.set("contract", contractId);
  } else {
    url.searchParams.delete("contract");
  }
  window.history[replace ? "replaceState" : "pushState"]({}, "", url);
}

const INITIAL_ROUTE = readAppRoute();

function StartupScreen() {
  return (
    <div className="startup-screen">
      <div className="startup-mark"><Scale size={30} strokeWidth={1.5} /></div>
      <span className="eyebrow">CONTRACT REVIEW AGENT V3.1</span>
      <h1>契约镜</h1>
      <div className="startup-loading">
        <LoaderCircle size={18} className="spin" />
        <span>正在验证安全会话</span>
      </div>
    </div>
  );
}

export default function App() {
  const [theme, setTheme] = useState(
    () => document.documentElement.dataset.theme || "light",
  );
  const [booting, setBooting] = useState(true);
  const [currentUser, setCurrentUser] = useState(null);
  const [contracts, setContracts] = useState([]);
  const [contractPage, setContractPage] = useState({
    page: 1,
    page_size: 20,
    pages: 0,
    total: 0,
  });
  const [contractQuery, setContractQuery] = useState({
    q: "",
    status: "",
    risk_level: "",
    page: 1,
    page_size: 20,
  });
  const [contractSummary, setContractSummary] = useState(null);
  const [contractsLoading, setContractsLoading] = useState(false);
  const [section, setSection] = useState(INITIAL_ROUTE.section);
  const [selectedId, setSelectedId] = useState(INITIAL_ROUTE.contractId);
  const [detail, setDetail] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState("");
  const [users, setUsers] = useState([]);
  const [serverConfig, setServerConfig] = useState({ max_upload_mb: 20 });
  const [notifications, setNotifications] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [ruleSets, setRuleSets] = useState([]);
  const [ruleSetsLoading, setRuleSetsLoading] = useState(false);
  const [approvalTemplates, setApprovalTemplates] = useState([]);
  const [approvalTemplateContracts, setApprovalTemplateContracts] = useState([]);
  const [approvalTemplatesLoading, setApprovalTemplatesLoading] = useState(false);
  const [auditEvents, setAuditEvents] = useState([]);
  const [auditLoading, setAuditLoading] = useState(false);
  const [evaluation, setEvaluation] = useState(null);
  const [evaluationLoading, setEvaluationLoading] = useState(false);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [uploadMode, setUploadMode] = useState("create");
  const [passwordOpen, setPasswordOpen] = useState(false);
  const [loginNotice, setLoginNotice] = useState(
    INITIAL_AUTH_PARAMS.ssoError
      ? `企业单点登录失败：${INITIAL_AUTH_PARAMS.ssoError}`
      : "",
  );
  const [forgotPasswordOpen, setForgotPasswordOpen] = useState(
    Boolean(INITIAL_AUTH_PARAMS.resetToken),
  );
  const [passwordResetToken, setPasswordResetToken] = useState(
    INITIAL_AUTH_PARAMS.resetToken,
  );
  const [sessionsOpen, setSessionsOpen] = useState(false);
  const [sessionsLoading, setSessionsLoading] = useState(false);
  const [sessions, setSessions] = useState([]);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [toast, setToast] = useState(null);
  const contractRequestRef = useRef(0);

  const notify = useCallback((message, kind = "success") => {
    setToast({ message, kind, id: Date.now() });
  }, []);

  useEffect(() => {
    if (!toast) return undefined;
    const timer = window.setTimeout(() => setToast(null), 4200);
    return () => window.clearTimeout(timer);
  }, [toast]);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("contract-review-theme", theme);
    const meta = document.getElementById("theme-color-meta");
    if (meta) meta.setAttribute("content", theme === "dark" ? "#0e0f12" : "#ffffff");
  }, [theme]);

  useEffect(() => {
    if (!INITIAL_AUTH_PARAMS.resetToken && !INITIAL_AUTH_PARAMS.ssoError) {
      return;
    }
    const url = new URL(window.location.href);
    url.searchParams.delete("reset_token");
    url.searchParams.delete("sso_error");
    const hash = new URLSearchParams(url.hash.replace(/^#/, ""));
    hash.delete("reset_token");
    hash.delete("sso_error");
    url.hash = hash.toString();
    window.history.replaceState({}, "", url);
  }, []);

  const loadContracts = useCallback(async (silent = false, overrides = {}) => {
    const requestId = ++contractRequestRef.current;
    if (!silent) setContractsLoading(true);
    try {
      const data = await api.searchContracts({ ...contractQuery, ...overrides });
      if (requestId !== contractRequestRef.current) return;
      setContracts(data.items);
      setContractPage({
        page: data.page,
        page_size: data.page_size,
        pages: data.pages,
        total: data.total,
      });
    } catch (err) {
      if (err.status !== 401) notify(err.message, "error");
    } finally {
      if (!silent && requestId === contractRequestRef.current) {
        setContractsLoading(false);
      }
    }
  }, [contractQuery, notify]);

  const loadContractSummary = useCallback(async () => {
    try {
      setContractSummary(await api.contractSummary());
    } catch (err) {
      if (err.status !== 401) notify(err.message, "error");
    }
  }, [notify]);

  const loadNotifications = useCallback(async () => {
    try {
      const data = await api.notifications(false);
      setNotifications(data.items);
      setUnreadCount(data.unread_count);
    } catch (err) {
      if (err.status !== 401) notify(err.message, "error");
    }
  }, [notify]);

  const loadSession = useCallback(async () => {
    setBooting(true);
    try {
      const { user } = await api.me();
      setCurrentUser(user);
      const [userResult, configResult] = await Promise.allSettled([
        api.users(),
        api.systemConfig(),
        loadContracts(),
        loadContractSummary(),
        loadNotifications(),
      ]);
      if (userResult.status === "fulfilled") {
        setUsers(userResult.value);
      } else if (userResult.reason?.status !== 401) {
        notify(
          userResult.reason?.message || "用户列表暂时无法载入，请稍后刷新。",
          "error",
        );
      }
      if (configResult.status === "fulfilled") {
        setServerConfig(configResult.value);
      } else if (configResult.reason?.status !== 401) {
        notify("系统配置暂时无法载入，将使用默认上传限制。", "error");
      }
    } catch (err) {
      if (!(err instanceof ApiError) || err.status !== 401) {
        notify(err.message || "无法连接后端服务。", "error");
      }
      setCurrentUser(null);
    } finally {
      setBooting(false);
    }
  }, [loadContractSummary, loadContracts, loadNotifications, notify]);

  const updateContractQuery = useCallback((patch) => {
    const next = {
      ...contractQuery,
      ...patch,
      page: patch.page || 1,
    };
    setContractQuery(next);
    loadContracts(false, next);
  }, [contractQuery, loadContracts]);

  const changeContractPage = useCallback((page) => {
    const next = { ...contractQuery, page };
    setContractQuery(next);
    loadContracts(false, next);
  }, [contractQuery, loadContracts]);

  useEffect(() => {
    loadSession();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!currentUser) return undefined;
    const handleUnauthorized = () => {
      setLoginNotice("登录会话已失效，请重新登录。");
      setCurrentUser(null);
      setSelectedId(null);
      setDetail(null);
      setContracts([]);
      setContractSummary(null);
      setSessionsOpen(false);
      setSessions([]);
      setApprovalTemplates([]);
      setApprovalTemplateContracts([]);
      setSection("dashboard");
      writeAppRoute("dashboard", null, { replace: true });
    };
    window.addEventListener("contract-review:unauthorized", handleUnauthorized);
    return () => {
      window.removeEventListener("contract-review:unauthorized", handleUnauthorized);
    };
  }, [currentUser]);

  useEffect(() => {
    if (!currentUser) return;
    const restricted =
      (["rules", "approval-templates", "evaluation"].includes(section) &&
        currentUser.role !== ROLE_ADMIN) ||
      (section === "audit" && !LEAD_ROLES.has(currentUser.role));
    if (restricted) {
      setSection("dashboard");
      setSelectedId(null);
      setDetail(null);
      writeAppRoute("dashboard", null, { replace: true });
    }
  }, [currentUser, section]);

  useEffect(() => {
    if (!currentUser) return undefined;
    const applyRoute = () => {
      const route = readAppRoute();
      setSection(route.section);
      setSelectedId(route.contractId);
      setDetail(null);
      if (route.section === "dashboard" || route.section === "queue") {
        const next = {
          ...contractQuery,
          q: "",
          status:
            route.section === "queue"
              ? queueStatusForRole(currentUser.role)
              : "",
          risk_level: "",
          page: 1,
        };
        setContractQuery(next);
        loadContracts(false, next);
        loadContractSummary();
      }
      if (route.section === "rules") loadRuleSets();
      if (route.section === "approval-templates") loadApprovalTemplates();
      if (route.section === "audit") loadAudit();
      if (route.section === "evaluation") loadEvaluation();
    };
    window.addEventListener("popstate", applyRoute);
    return () => window.removeEventListener("popstate", applyRoute);
  }, [currentUser]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!currentUser) return;
    const canAccessSection =
      (!["rules", "approval-templates", "evaluation"].includes(section) ||
        currentUser.role === ROLE_ADMIN) &&
      (section !== "audit" || LEAD_ROLES.has(currentUser.role));
    if (!canAccessSection) return;
    if (section === "queue" && !contractQuery.status) {
      const next = {
        ...contractQuery,
        status: queueStatusForRole(currentUser.role),
        page: 1,
      };
      setContractQuery(next);
      loadContracts(false, next);
    }
    if (section === "rules" && ruleSets.length === 0) loadRuleSets();
    if (section === "approval-templates" && approvalTemplates.length === 0) {
      loadApprovalTemplates();
    }
    if (section === "audit" && auditEvents.length === 0) loadAudit();
    if (section === "evaluation" && evaluation === null) loadEvaluation();
  }, [currentUser?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!currentUser) return undefined;
    const source = new EventSource("/api/notifications/stream");
    source.addEventListener("notifications", (event) => {
      try {
        const data = JSON.parse(event.data);
        setNotifications((items) => {
          const merged = [...data.items, ...items];
          const deduped = new Map(merged.map((item) => [item.id, item]));
          return [...deduped.values()]
            .sort((left, right) => new Date(right.created_at) - new Date(left.created_at))
            .slice(0, 80);
        });
        setUnreadCount(data.unread_count);
      } catch {
        loadNotifications();
      }
    });
    source.onerror = () => {
      loadNotifications();
    };
    return () => source.close();
  }, [currentUser, loadNotifications]);

  useEffect(() => {
    if (!selectedId || !currentUser) {
      setDetail(null);
      return undefined;
    }
    let active = true;
    setDetailLoading(true);
    setDetailError("");
    api
      .contract(selectedId)
      .then((data) => {
        if (active) setDetail(data);
      })
      .catch((err) => {
        if (active) {
          setDetail(null);
          setDetailError(err.message);
        }
      })
      .finally(() => {
        if (active) setDetailLoading(false);
      });
    return () => {
      active = false;
    };
  }, [selectedId, currentUser]);

  useEffect(() => {
    if (!selectedId || !isProcessing(detail)) return undefined;
    let active = true;
    const timer = window.setInterval(async () => {
      try {
        const data = await api.contract(selectedId);
        if (!active) return;
        setDetail(data);
        await Promise.all([loadContracts(true), loadContractSummary()]);
        if (!isProcessing(data)) {
          notify(
            data.processing_status === "FAILED"
              ? "合同处理失败，请在审阅页查看原因并重试。"
              : "合同异步处理已完成。",
            data.processing_status === "FAILED" ? "error" : "success",
          );
        }
      } catch (err) {
        if (!active || err.status === 401) return;
        if (err.status === 404) {
          active = false;
          setSelectedId(null);
          setDetail(null);
          setSection("dashboard");
          writeAppRoute("dashboard", null, { replace: true });
          notify("合同解析失败，未完成版本已撤销，请重新上传。", "error");
          await Promise.all([loadContracts(true), loadContractSummary()]);
        } else {
          notify(err.message, "error");
        }
      }
    }, 2500);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [selectedId, detail?.processing_status, loadContractSummary, loadContracts, notify]);

  useEffect(() => {
    if (!contracts.some(isProcessing)) return undefined;
    const timer = window.setInterval(() => {
      loadContracts(true);
      loadContractSummary();
    }, 2500);
    return () => window.clearInterval(timer);
  }, [contracts, loadContractSummary, loadContracts]);

  async function login(email, password) {
    await api.login(email, password);
    setLoginNotice("");
    await loadSession();
  }

  async function logout() {
    await api.logout();
    setLoginNotice("");
    setCurrentUser(null);
    setContracts([]);
    setContractSummary(null);
    setContractQuery({
      q: "",
      status: "",
      risk_level: "",
      page: 1,
      page_size: 20,
    });
    setNotifications([]);
    setApprovalTemplates([]);
    setApprovalTemplateContracts([]);
    setDetail(null);
    setSection("dashboard");
    writeAppRoute("dashboard", null, { replace: true });
  }

  async function changePassword(currentPassword, newPassword) {
    await api.changePassword(currentPassword, newPassword);
    setLoginNotice("密码已修改，请使用新密码重新登录。");
    setCurrentUser(null);
    setPasswordOpen(false);
    writeAppRoute("dashboard", null, { replace: true });
  }

  async function requestPasswordReset(email) {
    return api.forgotPassword(email);
  }

  async function resetPassword(token, newPassword) {
    await api.resetPassword(token, newPassword);
    setPasswordResetToken("");
    setLoginNotice("密码已重置，请使用新密码重新登录。");
    setForgotPasswordOpen(false);
  }

  async function loadSessions() {
    setSessionsLoading(true);
    try {
      setSessions(await api.sessions());
    } catch (err) {
      notify(err.message, "error");
    } finally {
      setSessionsLoading(false);
    }
  }

  async function openSessions() {
    setSessionsOpen(true);
    await loadSessions();
  }

  async function revokeSession(sessionId) {
    const current = sessions.find((session) => session.id === sessionId)?.current;
    await api.revokeSession(sessionId);
    if (current) {
      setSessionsOpen(false);
      setSessions([]);
      setCurrentUser(null);
      setContracts([]);
      setNotifications([]);
      notify("当前设备会话已撤销，请重新登录。");
      return;
    }
    await loadSessions();
    notify("登录会话已撤销。");
  }

  async function revokeOtherSessions() {
    const result = await api.revokeOtherSessions();
    await loadSessions();
    notify(`已撤销 ${result.count} 个其他会话。`);
  }

  async function loadRuleSets() {
    setRuleSetsLoading(true);
    try {
      setRuleSets(await api.ruleSets());
    } catch (err) {
      notify(err.message, "error");
    } finally {
      setRuleSetsLoading(false);
    }
  }

  async function loadApprovalTemplates() {
    setApprovalTemplatesLoading(true);
    try {
      const [templates, contractPage] = await Promise.all([
        api.approvalTemplates(),
        api.searchContracts({ page: 1, page_size: 100 }),
      ]);
      setApprovalTemplates(templates);
      setApprovalTemplateContracts(contractPage.items);
    } catch (err) {
      notify(err.message, "error");
    } finally {
      setApprovalTemplatesLoading(false);
    }
  }

  async function loadAudit() {
    setAuditLoading(true);
    try {
      setAuditEvents(await api.audit());
    } catch (err) {
      notify(err.message, "error");
    } finally {
      setAuditLoading(false);
    }
  }

  async function loadEvaluation() {
    setEvaluationLoading(true);
    try {
      setEvaluation(await api.latestEvaluation());
    } catch (err) {
      notify(err.message, "error");
    } finally {
      setEvaluationLoading(false);
    }
  }

  function navigate(nextSection) {
    writeAppRoute(nextSection);
    setSection(nextSection);
    setSelectedId(null);
    setDetail(null);
    if (nextSection === "dashboard" || nextSection === "queue") {
      const status =
        nextSection === "queue"
          ? queueStatusForRole(currentUser.role)
          : "";
      const next = {
        ...contractQuery,
        q: "",
        status,
        risk_level: "",
        page: 1,
      };
      setContractQuery(next);
      loadContracts(false, next);
      loadContractSummary();
    }
    if (nextSection === "rules") loadRuleSets();
    if (nextSection === "approval-templates") loadApprovalTemplates();
    if (nextSection === "audit") loadAudit();
    if (nextSection === "evaluation") loadEvaluation();
  }

  function openContract(id) {
    writeAppRoute("contract", id);
    setSelectedId(id);
    setDetail(null);
    setSection("contract");
  }

  function openUpload() {
    setUploadMode("create");
    setUploadOpen(true);
  }

  function openRevision() {
    setUploadMode("revision");
    setUploadOpen(true);
  }

  async function createContract(values) {
    const created = await api.uploadContract(values);
    setDetail(created);
    setSelectedId(created.id);
    setSection("contract");
    await Promise.all([loadContracts(), loadContractSummary()]);
    notify(
      created.processing_status === "COMPLETED"
        ? "合同已完成解析与规则审阅。"
        : "合同已进入异步处理队列。",
    );
  }

  async function uploadRevision(values) {
    const updated = await api.uploadVersion(detail.id, values);
    setDetail(updated);
    await Promise.all([loadContracts(), loadContractSummary()]);
    notify(`已创建 v${updated.latest_version_no}，正在重新审阅。`);
  }

  async function refreshDetail() {
    if (!selectedId) return;
    setDetailLoading(true);
    try {
      const [data] = await Promise.all([
        api.contract(selectedId),
        loadContracts(),
        loadContractSummary(),
        loadNotifications(),
      ]);
      setDetail(data);
      notify("合同数据已刷新。");
    } catch (err) {
      notify(err.message, "error");
    } finally {
      setDetailLoading(false);
    }
  }

  async function mutateDetail(action, message) {
    const updated = await action();
    setDetail(updated);
    await Promise.all([loadContracts(), loadContractSummary(), loadNotifications()]);
    notify(message);
    return updated;
  }

  async function submitContract(values) {
    return mutateDetail(
      () => api.submit(detail.id, values),
      "合同已提交人工审批。",
    );
  }

  async function decideContract(decision, comment) {
    return mutateDetail(
      () => api.decide(detail.id, decision, comment),
      decision === "APPROVED" ? "审批步骤已通过。" : decision === "RETURNED" ? "合同已退回修订。" : "合同已拒绝。",
    );
  }

  async function assignContract(assignedLegalId, dueAt) {
    return mutateDetail(
      () => api.assign(detail.id, assignedLegalId, dueAt),
      "法务负责人已更新。",
    );
  }

  async function remindContract(message) {
    return mutateDetail(
      () => api.remind(detail.id, message),
      "催办通知已发送。",
    );
  }

  async function transferApproval(stepId, targetUserId, note) {
    return mutateDetail(
      () => api.transferApproval(detail.id, stepId, targetUserId, note),
      "审批步骤已转交。",
    );
  }

  async function updateRisk(riskId, status, note) {
    return mutateDetail(
      () => api.updateRisk(detail.id, riskId, status, note),
      "风险处置已记录。",
    );
  }

  async function retryProcessing() {
    const failed = detail.processing_jobs?.find((item) => item.status === "FAILED");
    if (!failed) return;
    return mutateDetail(
      () => api.retryProcessing(detail.id, failed.id),
      "处理任务已重新进入队列。",
    );
  }

  async function exportReport(kind, format) {
    try {
      await api.exportReport(detail.id, kind, format);
      notify(`${kind === "review" ? "审阅报告" : "修订备忘录"}已导出。`);
      await refreshDetail();
    } catch (err) {
      notify(err.message, "error");
    }
  }

  async function readNotification(id) {
    await api.markNotificationRead(id);
    await loadNotifications();
  }

  async function readAllNotifications() {
    await api.markAllNotificationsRead();
    await loadNotifications();
  }

  async function downloadVersion() {
    if (!detail?.current_version) return;
    try {
      await api.downloadOriginal(detail.id, detail.latest_version_no, detail.current_version.filename);
    } catch (err) {
      notify(err.message, "error");
    }
  }

  async function createRuleDraft(contractType, payload) {
    const result = await api.createRuleDraft(contractType, payload);
    await loadRuleSets();
    notify("规则集草稿已创建。");
    return result;
  }

  async function updateRuleDraft(versionId, changes) {
    const result = await api.updateRuleDraft(versionId, changes);
    await loadRuleSets();
    notify("规则草稿已保存。");
    return result;
  }

  async function simulateRuleDraft(versionId) {
    const result = await api.simulateRuleDraft(versionId);
    await loadRuleSets();
    notify("历史合同模拟已完成。");
    return result;
  }

  async function publishRuleDraft(versionId, notes) {
    const result = await api.publishRuleDraft(versionId, notes);
    await loadRuleSets();
    notify("规则集版本已发布。");
    return result;
  }

  async function createApprovalTemplate(payload) {
    const result = await api.createApprovalTemplate(payload);
    await loadApprovalTemplates();
    notify("审批模板已创建。");
    return result;
  }

  async function updateApprovalTemplate(templateId, changes) {
    const result = await api.updateApprovalTemplate(templateId, changes);
    await loadApprovalTemplates();
    notify("审批模板已更新。");
    return result;
  }

  async function previewApprovalTemplate(payload) {
    return api.previewApprovalTemplate(payload);
  }

  async function runEvaluation() {
    const result = await api.runEvaluation();
    setEvaluation(result);
    notify(
      result.status === "PASS" ? "200+ 份样例回归通过。" : "离线评测发现质量回归。",
      result.status === "PASS" ? "success" : "error",
    );
  }

  if (booting) return <StartupScreen />;
  if (!currentUser) {
    return (
      <>
        <LoginScreen
          onLogin={login}
          onForgotPassword={() => {
            setPasswordResetToken("");
            setForgotPasswordOpen(true);
          }}
          bootError={loginNotice}
          theme={theme}
          onToggleTheme={() => setTheme((value) => (value === "dark" ? "light" : "dark"))}
        />
        <ForgotPasswordDialog
          open={forgotPasswordOpen}
          onClose={() => {
            setForgotPasswordOpen(false);
            setPasswordResetToken("");
          }}
          initialToken={passwordResetToken}
          onRequest={requestPasswordReset}
          onReset={resetPassword}
        />
        <Toast toast={toast} onClose={() => setToast(null)} />
      </>
    );
  }

  const queueCount = contractSummary?.queue_count || 0;

  return (
    <div className="app-shell">
      <Sidebar
        section={section}
        onNavigate={navigate}
        currentUser={currentUser}
        queueCount={queueCount}
        mobileOpen={mobileNavOpen}
        onClose={() => setMobileNavOpen(false)}
      />
      <main className="main-shell">
        <TopBar
          section={section}
          onNavigate={navigate}
          currentUser={currentUser}
          queueCount={queueCount}
          notifications={notifications}
          unreadCount={unreadCount}
          onToggleMenu={() => setMobileNavOpen(true)}
          onLogout={logout}
          onChangePassword={() => setPasswordOpen(true)}
          onOpenSessions={openSessions}
          onNotificationRead={readNotification}
          onMarkAllNotificationsRead={readAllNotifications}
          onOpenContract={openContract}
          theme={theme}
          onToggleTheme={() => setTheme((value) => (value === "dark" ? "light" : "dark"))}
        />
        <div className="page-container">
          {(section === "dashboard" || section === "queue") && (
            <Dashboard
              contracts={contracts}
              summary={contractSummary}
              queryState={contractQuery}
              pagination={contractPage}
              loading={contractsLoading}
              queueMode={section === "queue"}
              currentUser={currentUser}
              onOpen={openContract}
              onUpload={openUpload}
              onQueryChange={updateContractQuery}
              onPageChange={changeContractPage}
            />
          )}
          {section === "contract" && (
            <ContractWorkspace
              contract={detail}
              loading={detailLoading}
              error={detailError}
              currentUser={currentUser}
              users={users}
              onBack={() => navigate("dashboard")}
              onRefresh={refreshDetail}
              onUploadRevision={openRevision}
              onDownload={downloadVersion}
              onSubmitContract={submitContract}
              onDecision={decideContract}
              onAssign={assignContract}
              onTransfer={transferApproval}
              onRemind={remindContract}
              onRiskUpdate={updateRisk}
              onExportReport={exportReport}
              onRetryProcessing={retryProcessing}
            />
          )}
          {section === "rules" && currentUser.role === ROLE_ADMIN && (
            <RuleGovernancePanel
              ruleSets={ruleSets}
              contracts={contracts}
              loading={ruleSetsLoading}
              onCreateDraft={createRuleDraft}
              onUpdateDraft={updateRuleDraft}
              onSimulate={simulateRuleDraft}
              onPublish={publishRuleDraft}
            />
          )}
          {section === "approval-templates" && currentUser.role === ROLE_ADMIN && (
            <ApprovalTemplatesPanel
              templates={approvalTemplates}
              contracts={approvalTemplateContracts}
              users={users}
              loading={approvalTemplatesLoading}
              onCreate={createApprovalTemplate}
              onUpdate={updateApprovalTemplate}
              onPreview={previewApprovalTemplate}
            />
          )}
          {section === "audit" && LEAD_ROLES.has(currentUser.role) && (
            <AuditPanel events={auditEvents} loading={auditLoading} />
          )}
          {section === "evaluation" && currentUser.role === ROLE_ADMIN && (
            <EvaluationPanel evaluation={evaluation} loading={evaluationLoading} onRun={runEvaluation} />
          )}
          {!["dashboard", "queue", "contract", "rules", "approval-templates", "audit", "evaluation"].includes(section) && (
            <EmptyState icon={AlertTriangle} title="页面不存在" />
          )}
        </div>
      </main>

      <UploadDialog
        open={uploadOpen}
        onClose={() => setUploadOpen(false)}
        mode={uploadMode}
        contract={detail}
        maxUploadMb={serverConfig.max_upload_mb}
        onSubmit={uploadMode === "revision" ? uploadRevision : createContract}
      />
      <ChangePasswordDialog
        open={passwordOpen}
        onClose={() => setPasswordOpen(false)}
        onSubmit={changePassword}
      />
      <ForgotPasswordDialog
        open={forgotPasswordOpen}
        onClose={() => {
          setForgotPasswordOpen(false);
          setPasswordResetToken("");
        }}
        initialToken={passwordResetToken}
        onRequest={requestPasswordReset}
        onReset={resetPassword}
      />
      <SessionsDialog
        open={sessionsOpen}
        onClose={() => setSessionsOpen(false)}
        sessions={sessions}
        loading={sessionsLoading}
        onRefresh={loadSessions}
        onRevoke={revokeSession}
        onRevokeOthers={revokeOtherSessions}
      />
      <Toast toast={toast} onClose={() => setToast(null)} />
    </div>
  );
}
