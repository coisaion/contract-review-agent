import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, LoaderCircle, Scale } from "lucide-react";
import { api, ApiError } from "./lib/api";
import { AuditPanel, EvaluationPanel, RuleGovernancePanel } from "./components/AdminViews";
import ContractWorkspace from "./components/ContractWorkspace";
import Dashboard from "./components/Dashboard";
import { UploadDialog } from "./components/Dialogs";
import { ChangePasswordDialog, LoginScreen } from "./components/AuthScreens";
import { Sidebar, TopBar } from "./components/Shell";
import { EmptyState, Toast } from "./components/UI";
import { isProcessing, queueContracts } from "./lib/tasks";

function StartupScreen() {
  return (
    <div className="startup-screen">
      <div className="startup-mark"><Scale size={30} strokeWidth={1.5} /></div>
      <span className="eyebrow">CONTRACT REVIEW AGENT V2</span>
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
  const [contractsLoading, setContractsLoading] = useState(false);
  const [section, setSection] = useState("dashboard");
  const [selectedId, setSelectedId] = useState(null);
  const [detail, setDetail] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState("");
  const [users, setUsers] = useState([]);
  const [notifications, setNotifications] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [ruleSets, setRuleSets] = useState([]);
  const [ruleSetsLoading, setRuleSetsLoading] = useState(false);
  const [auditEvents, setAuditEvents] = useState([]);
  const [auditLoading, setAuditLoading] = useState(false);
  const [evaluation, setEvaluation] = useState(null);
  const [evaluationLoading, setEvaluationLoading] = useState(false);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [uploadMode, setUploadMode] = useState("create");
  const [passwordOpen, setPasswordOpen] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [toast, setToast] = useState(null);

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

  const loadContracts = useCallback(async (silent = false) => {
    if (!silent) setContractsLoading(true);
    try {
      setContracts(await api.contracts());
    } catch (err) {
      if (err.status !== 401) notify(err.message, "error");
    } finally {
      if (!silent) setContractsLoading(false);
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
      const [userList] = await Promise.all([api.users(), loadContracts(), loadNotifications()]);
      setUsers(userList);
    } catch (err) {
      if (!(err instanceof ApiError) || err.status !== 401) {
        notify(err.message || "无法连接后端服务。", "error");
      }
      setCurrentUser(null);
    } finally {
      setBooting(false);
    }
  }, [loadContracts, loadNotifications, notify]);

  useEffect(() => {
    loadSession();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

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
        await loadContracts(true);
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
          notify("合同解析失败，未完成版本已撤销，请重新上传。", "error");
          await loadContracts(true);
        } else {
          notify(err.message, "error");
        }
      }
    }, 2500);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [selectedId, detail?.processing_status, loadContracts, notify]);

  useEffect(() => {
    if (!contracts.some(isProcessing)) return undefined;
    const timer = window.setInterval(() => {
      loadContracts(true);
    }, 2500);
    return () => window.clearInterval(timer);
  }, [contracts, loadContracts]);

  async function login(email, password) {
    await api.login(email, password);
    await loadSession();
  }

  async function logout() {
    await api.logout();
    setCurrentUser(null);
    setContracts([]);
    setNotifications([]);
    setDetail(null);
    setSection("dashboard");
  }

  async function changePassword(currentPassword, newPassword) {
    await api.changePassword(currentPassword, newPassword);
    notify("密码已修改，请重新登录。");
    setCurrentUser(null);
    setPasswordOpen(false);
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
    setSection(nextSection);
    setSelectedId(null);
    setDetail(null);
    if (nextSection === "rules") loadRuleSets();
    if (nextSection === "audit") loadAudit();
    if (nextSection === "evaluation") loadEvaluation();
  }

  function openContract(id) {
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
    await loadContracts();
    notify(
      created.processing_status === "COMPLETED"
        ? "合同已完成解析与规则审阅。"
        : "合同已进入异步处理队列。",
    );
  }

  async function uploadRevision(values) {
    const updated = await api.uploadVersion(detail.id, values);
    setDetail(updated);
    await loadContracts();
    notify(`已创建 v${updated.latest_version_no}，正在重新审阅。`);
  }

  async function refreshDetail() {
    if (!selectedId) return;
    setDetailLoading(true);
    try {
      const [data] = await Promise.all([api.contract(selectedId), loadContracts(), loadNotifications()]);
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
    await Promise.all([loadContracts(), loadNotifications()]);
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

  async function runEvaluation() {
    const result = await api.runEvaluation();
    setEvaluation(result);
    notify(
      result.status === "PASS" ? "60 份样例回归通过。" : "离线评测发现质量回归。",
      result.status === "PASS" ? "success" : "error",
    );
  }

  if (booting) return <StartupScreen />;
  if (!currentUser) {
    return (
      <LoginScreen
        onLogin={login}
        theme={theme}
        onToggleTheme={() => setTheme((value) => (value === "dark" ? "light" : "dark"))}
      />
    );
  }

  const queueCount = queueContracts(contracts, currentUser).length;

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
              loading={contractsLoading}
              queueMode={section === "queue"}
              currentUser={currentUser}
              onOpen={openContract}
              onUpload={openUpload}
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
              onRemind={remindContract}
              onRiskUpdate={updateRisk}
              onExportReport={exportReport}
              onRetryProcessing={retryProcessing}
            />
          )}
          {section === "rules" && currentUser.role === "admin" && (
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
          {section === "audit" && (currentUser.role === "admin" || currentUser.role === "legal_lead") && (
            <AuditPanel events={auditEvents} loading={auditLoading} />
          )}
          {section === "evaluation" && currentUser.role === "admin" && (
            <EvaluationPanel evaluation={evaluation} loading={evaluationLoading} onRun={runEvaluation} />
          )}
          {!["dashboard", "queue", "contract", "rules", "audit", "evaluation"].includes(section) && (
            <EmptyState icon={AlertTriangle} title="页面不存在" />
          )}
        </div>
      </main>

      <UploadDialog
        open={uploadOpen}
        onClose={() => setUploadOpen(false)}
        mode={uploadMode}
        contract={detail}
        onSubmit={uploadMode === "revision" ? uploadRevision : createContract}
      />
      <ChangePasswordDialog
        open={passwordOpen}
        onClose={() => setPasswordOpen(false)}
        onSubmit={changePassword}
      />
      <Toast toast={toast} onClose={() => setToast(null)} />
    </div>
  );
}
