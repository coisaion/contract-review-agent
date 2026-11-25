import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, LoaderCircle, Scale } from "lucide-react";
import { api } from "./lib/api";
import { ROLE_LABELS } from "./lib/format";
import { AuditPanel, EvaluationPanel, RulesPanel } from "./components/AdminViews";
import ContractWorkspace from "./components/ContractWorkspace";
import Dashboard from "./components/Dashboard";
import { UploadDialog } from "./components/Dialogs";
import { Sidebar, TopBar } from "./components/Shell";
import { EmptyState, Toast } from "./components/UI";

const USER_STORAGE_KEY = "contract-review-user";

function StartupScreen({ error, onRetry }) {
  return (
    <div className="startup-screen">
      <div className="startup-mark"><Scale size={30} strokeWidth={1.5} /></div>
      <span className="eyebrow">CONTRACT REVIEW AGENT</span>
      <h1>契约镜</h1>
      {error ? (
        <div className="startup-error">
          <AlertTriangle size={19} />
          <span>{error}</span>
          <button type="button" className="button button-secondary" onClick={onRetry}>重新连接</button>
        </div>
      ) : (
        <div className="startup-loading">
          <LoaderCircle size={18} className="spin" />
          <span>正在准备本地审阅工作区</span>
        </div>
      )}
    </div>
  );
}

export default function App() {
  const [userId, setUserId] = useState(
    () => localStorage.getItem(USER_STORAGE_KEY) || "user-submitter",
  );
  const [users, setUsers] = useState([]);
  const [contracts, setContracts] = useState([]);
  const [section, setSection] = useState("dashboard");
  const [selectedId, setSelectedId] = useState(null);
  const [detail, setDetail] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState("");
  const [contractsLoading, setContractsLoading] = useState(true);
  const [booting, setBooting] = useState(true);
  const [bootError, setBootError] = useState("");
  const [rules, setRules] = useState([]);
  const [rulesLoading, setRulesLoading] = useState(false);
  const [auditEvents, setAuditEvents] = useState([]);
  const [auditLoading, setAuditLoading] = useState(false);
  const [evaluation, setEvaluation] = useState(null);
  const [evaluationLoading, setEvaluationLoading] = useState(false);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [uploadMode, setUploadMode] = useState("create");
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [toast, setToast] = useState(null);

  const currentUser = users.find((user) => user.id === userId) || users[0];

  const notify = useCallback((message, kind = "success") => {
    setToast({ message, kind, id: Date.now() });
  }, []);

  useEffect(() => {
    if (!toast) return undefined;
    const timer = window.setTimeout(() => setToast(null), 4200);
    return () => window.clearTimeout(timer);
  }, [toast]);

  const loadContracts = useCallback(async (actorId = userId) => {
    setContractsLoading(true);
    try {
      const data = await api.contracts(actorId);
      setContracts(data);
      return data;
    } catch (err) {
      notify(err.message, "error");
      return [];
    } finally {
      setContractsLoading(false);
    }
  }, [notify, userId]);

  const bootstrap = useCallback(async () => {
    setBooting(true);
    setBootError("");
    try {
      const userList = await api.users(userId);
      setUsers(userList);
      const resolvedUser = userList.find((user) => user.id === userId) || userList[0];
      if (!resolvedUser) throw new Error("系统没有可用用户。");
      if (resolvedUser.id !== userId) {
        setUserId(resolvedUser.id);
        localStorage.setItem(USER_STORAGE_KEY, resolvedUser.id);
      }
      await loadContracts(resolvedUser.id);
    } catch (err) {
      setBootError(err.message || "无法连接后端服务。");
    } finally {
      setBooting(false);
    }
  }, [loadContracts, userId]);

  useEffect(() => {
    bootstrap();
    // Bootstrap should rerun when the selected identity changes.
  }, [userId]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      return;
    }
    let active = true;
    setDetailLoading(true);
    setDetailError("");
    api
      .contract(userId, selectedId)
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
  }, [selectedId, userId]);

  useEffect(() => {
    const adminOnly = ["rules", "audit", "evaluation"].includes(section);
    if (adminOnly && currentUser?.role !== "admin") {
      setSection("dashboard");
    }
  }, [currentUser?.role, section]);

  async function loadRules(force = false) {
    if (rules.length > 0 && !force) return;
    setRulesLoading(true);
    try {
      const data = await api.rules(userId);
      setRules(data);
    } catch (err) {
      notify(err.message, "error");
    } finally {
      setRulesLoading(false);
    }
  }

  async function loadAudit() {
    setAuditLoading(true);
    try {
      const data = await api.audit(userId);
      setAuditEvents(data);
    } catch (err) {
      notify(err.message, "error");
    } finally {
      setAuditLoading(false);
    }
  }

  async function loadEvaluation() {
    setEvaluationLoading(true);
    try {
      const data = await api.latestEvaluation(userId);
      setEvaluation(data);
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
    if (nextSection === "rules") loadRules();
    if (nextSection === "audit") loadAudit();
    if (nextSection === "evaluation") loadEvaluation();
  }

  function openContract(id) {
    setSelectedId(id);
    setDetail(null);
    setSection("contract");
  }

  function switchUser(nextUserId) {
    localStorage.setItem(USER_STORAGE_KEY, nextUserId);
    setUserId(nextUserId);
    setSection("dashboard");
    setSelectedId(null);
    setDetail(null);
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
    const created = await api.uploadContract(userId, values);
    setDetail(created);
    setSelectedId(created.id);
    setSection("contract");
    await loadContracts();
    notify("合同已解析并完成规则审阅。");
  }

  async function uploadRevision(values) {
    const updated = await api.uploadVersion(userId, detail.id, values);
    setDetail(updated);
    await loadContracts();
    notify(`已创建 v${updated.latest_version_no}，并重新完成审阅。`);
  }

  async function refreshDetail() {
    if (!selectedId) return;
    setDetailLoading(true);
    try {
      const data = await api.contract(userId, selectedId);
      setDetail(data);
      await loadContracts();
      notify("合同数据已刷新。");
    } catch (err) {
      notify(err.message, "error");
    } finally {
      setDetailLoading(false);
    }
  }

  async function submitContract(comment) {
    const updated = await api.submit(userId, detail.id, comment);
    setDetail(updated);
    await loadContracts();
    notify("合同已提交人工审批。");
  }

  async function decideContract(decision, comment) {
    const updated = await api.decide(userId, detail.id, decision, comment);
    setDetail(updated);
    await loadContracts();
    const message =
      decision === "APPROVED" ? "合同已人工批准。" : decision === "RETURNED" ? "合同已退回修订。" : "合同已拒绝。";
    notify(message);
  }

  async function updateRisk(riskId, status, note) {
    const updated = await api.updateRisk(userId, detail.id, riskId, status, note);
    setDetail(updated);
    await loadContracts();
    notify("风险处置已记录。");
  }

  async function updateRule(ruleId, changes) {
    const updated = await api.updateRule(userId, ruleId, changes);
    setRules((items) => items.map((item) => (item.id === updated.id ? updated : item)));
    notify("规则已更新，后续审阅将使用新配置。");
  }

  async function runEvaluation() {
    const result = await api.runEvaluation(userId);
    setEvaluation(result);
    notify(result.status === "PASS" ? "离线评测通过回归门槛。" : "离线评测发现质量回归。", result.status === "PASS" ? "success" : "error");
    return result;
  }

  async function downloadVersion() {
    if (!detail?.current_version) return;
    try {
      const response = await fetch(
        `/api/contracts/${detail.id}/versions/${detail.latest_version_no}/file`,
        { headers: { "X-User-Id": userId } },
      );
      if (!response.ok) throw new Error("原始文件下载失败。");
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = detail.current_version.filename;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      notify(err.message, "error");
    }
  }

  function handleUserChange(nextUserId) {
    switchUser(nextUserId);
  }

  if (booting) {
    return <StartupScreen error={bootError} onRetry={bootstrap} />;
  }

  if (!currentUser) {
    return (
      <StartupScreen
        error={bootError || "没有可用用户，无法进入工作区。"}
        onRetry={bootstrap}
      />
    );
  }

  const queueCount =
    currentUser.role === "submitter"
      ? contracts.filter((item) => item.status === "CHANGES_REQUESTED").length
      : contracts.filter((item) => item.status === "PENDING_REVIEW").length;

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
          currentUser={currentUser}
          users={users}
          onUserChange={handleUserChange}
          onToggleMenu={() => setMobileNavOpen(true)}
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
              onBack={() => navigate("dashboard")}
              onRefresh={refreshDetail}
              onUploadRevision={openRevision}
              onDownload={downloadVersion}
              onSubmitContract={submitContract}
              onDecision={decideContract}
              onRiskUpdate={updateRisk}
            />
          )}
          {section === "rules" && currentUser.role === "admin" && (
            <RulesPanel rules={rules} loading={rulesLoading} onRuleUpdate={updateRule} />
          )}
          {section === "audit" && currentUser.role === "admin" && (
            <AuditPanel events={auditEvents} loading={auditLoading} />
          )}
          {section === "evaluation" && currentUser.role === "admin" && (
            <EvaluationPanel
              evaluation={evaluation}
              loading={evaluationLoading}
              onRun={runEvaluation}
            />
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
      <Toast toast={toast} onClose={() => setToast(null)} />
    </div>
  );
}
