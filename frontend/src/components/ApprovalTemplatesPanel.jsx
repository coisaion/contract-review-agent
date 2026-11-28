import { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  CheckCircle2,
  ChevronRight,
  Clock3,
  Filter,
  GitBranch,
  LoaderCircle,
  Plus,
  Save,
  TestTube2,
  Trash2,
  Users,
  Workflow,
} from "lucide-react";
import { TYPE_LABELS } from "../lib/format";
import {
  LEAD_ROLES,
  ROLE_FINANCE,
  ROLE_LEGAL,
  ROLE_LEGAL_LEAD,
} from "../lib/roles";
import { EmptyState, LoadingBlock, Modal, SelectMenu, TypeBadge } from "./UI";

const TYPE_ORDER = ["NDA", "PROCUREMENT", "SERVICE"];

const APPROVAL_ROLES = [
  { id: ROLE_LEGAL, label: "法务组", short: "法务", hint: "条款风险与合同文本审阅" },
  { id: ROLE_FINANCE, label: "财务组", short: "财务", hint: "付款、预算与金额条款" },
  { id: ROLE_LEGAL_LEAD, label: "法务主管组", short: "法务主管", hint: "高风险或最终审批确认" },
];

const APPROVAL_RISKS = [
  { id: "HIGH", label: "高风险" },
  { id: "MEDIUM", label: "中风险" },
  { id: "LOW", label: "低风险" },
  { id: "CLEAR", label: "无风险" },
];

const PRIORITY_OPTIONS = [
  { value: 10, label: "优先匹配", hint: "通常用于特定金额或特殊业务" },
  { value: 20, label: "次优先匹配", hint: "通常用于高风险合同" },
  { value: 100, label: "标准匹配", hint: "合同类型的常规审批流程" },
  { value: 900, label: "兜底模板", hint: "其他模板都不匹配时使用" },
];

function roleLabel(role) {
  return APPROVAL_ROLES.find((item) => item.id === role)?.short || role;
}

function conditionSummary(conditions = {}) {
  const parts = [];
  if (conditions.risk_levels?.length) {
    parts.push(
      `风险为 ${conditions.risk_levels
        .map((risk) => APPROVAL_RISKS.find((item) => item.id === risk)?.label || risk)
        .join("、")}`,
    );
  }
  if (conditions.amount_gte !== undefined) {
    parts.push(`金额不低于 ${Number(conditions.amount_gte).toLocaleString("zh-CN")} 元`);
  }
  if (conditions.amount_lt !== undefined) {
    parts.push(`金额低于 ${Number(conditions.amount_lt).toLocaleString("zh-CN")} 元`);
  }
  return parts.length ? parts.join("，") : "适用于全部合同";
}

function templateEditor(template) {
  const conditions = template?.conditions || {};
  const hasConditions = Object.keys(conditions).length > 0;
  return {
    id: template?.id,
    name: template?.name || "",
    contract_type: template?.contract_type,
    priority: template?.priority ?? 100,
    active: template?.active ?? true,
    conditionMode: hasConditions ? "conditional" : "all",
    riskLevels: conditions.risk_levels || [],
    amountGte:
      conditions.amount_gte !== undefined ? String(conditions.amount_gte) : "",
    amountLt:
      conditions.amount_lt !== undefined ? String(conditions.amount_lt) : "",
    steps: (template?.steps || [{ role: "legal" }]).map((step) => ({
      role: step.role,
      userId: step.user_id || "",
      timeoutHours:
        step.timeout_hours !== undefined ? String(step.timeout_hours) : "48",
      escalationUserId: step.escalate_to_user_id || "",
    })),
  };
}

function editorPayload(editor) {
  const conditions = {};
  if (editor.conditionMode === "conditional") {
    if (editor.riskLevels.length) conditions.risk_levels = editor.riskLevels;
    if (editor.amountGte !== "") conditions.amount_gte = Number(editor.amountGte);
    if (editor.amountLt !== "") conditions.amount_lt = Number(editor.amountLt);
  }
  const steps = editor.steps.map((step) => {
    const payload = { role: step.role };
    if (step.userId) payload.user_id = step.userId;
    if (step.timeoutHours !== "") payload.timeout_hours = Number(step.timeoutHours);
    if (step.escalationUserId) {
      payload.escalate_to_user_id = step.escalationUserId;
    }
    return payload;
  });
  return {
    name: editor.name.trim(),
    contract_type: editor.contract_type,
    priority: Number(editor.priority),
    active: editor.active,
    conditions,
    steps,
  };
}

function flowSentence(editor) {
  const condition =
    editor.conditionMode === "all"
      ? "所有合同"
      : conditionSummary({
          risk_levels: editor.riskLevels,
          ...(editor.amountGte !== "" ? { amount_gte: Number(editor.amountGte) } : {}),
          ...(editor.amountLt !== "" ? { amount_lt: Number(editor.amountLt) } : {}),
        });
  const route = editor.steps.map((step) => roleLabel(step.role)).join(" → ");
  return `当合同满足「${condition}」时，依次由 ${route} 审批。`;
}

export function ApprovalTemplatesPanel({
  templates,
  contracts = [],
  users = [],
  loading,
  onCreate,
  onUpdate,
  onPreview,
}) {
  const [type, setType] = useState("NDA");
  const [editing, setEditing] = useState(null);
  const [creating, setCreating] = useState(false);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [previewContractId, setPreviewContractId] = useState("");
  const [previewResult, setPreviewResult] = useState(null);

  const visible = useMemo(
    () => templates
      .filter((item) => item.contract_type === type)
      .sort((left, right) => left.priority - right.priority),
    [templates, type],
  );
  const typeContracts = contracts.filter(
    (contract) => contract.contract_type === (editing?.contract_type || type),
  );
  const escalationUsers = users.filter(
    (user) => LEAD_ROLES.has(user.role),
  );

  function beginEdit(template) {
    setEditing(templateEditor(template));
    setCreating(false);
    setPreviewResult(null);
    setPreviewContractId("");
    setError("");
  }

  function beginCreate() {
    setCreating(true);
    setEditing(
      templateEditor({
        name: "",
        contract_type: type,
        priority: 100,
        active: true,
        conditions: {},
        steps: [{ role: "legal" }],
      }),
    );
    setPreviewResult(null);
    setPreviewContractId("");
    setError("");
  }

  function updateStep(index, changes) {
    setEditing((current) => ({
      ...current,
      steps: current.steps.map((step, stepIndex) =>
        stepIndex === index ? { ...step, ...changes } : step,
      ),
    }));
    setPreviewResult(null);
  }

  function moveStep(index, direction) {
    setEditing((current) => {
      const next = [...current.steps];
      const target = index + direction;
      if (target < 0 || target >= next.length) return current;
      [next[index], next[target]] = [next[target], next[index]];
      return { ...current, steps: next };
    });
    setPreviewResult(null);
  }

  function removeStep(index) {
    setEditing((current) => ({
      ...current,
      steps: current.steps.filter((_step, stepIndex) => stepIndex !== index),
    }));
    setPreviewResult(null);
  }

  function addStep() {
    const used = new Set(editing.steps.map((step) => step.role));
    const role = APPROVAL_ROLES.find((item) => !used.has(item.id))?.id || "legal";
    setEditing((current) => ({
      ...current,
      steps: [
        ...current.steps,
        {
          role,
          userId: "",
          timeoutHours: "48",
          escalationUserId: "",
        },
      ],
    }));
    setPreviewResult(null);
  }

  function validateEditor() {
    if (editing.name.trim().length < 2) return "请填写至少 2 个字符的模板名称";
    if (!editing.steps.length) return "至少保留一个审批步骤";
    const roles = editing.steps.map((step) => step.role);
    if (new Set(roles).size !== roles.length) return "审批步骤不能重复使用同一审批组";
    if (
      editing.amountGte !== ""
      && editing.amountLt !== ""
      && Number(editing.amountGte) >= Number(editing.amountLt)
    ) {
      return "最低金额必须低于最高金额";
    }
    if (
      editing.steps.some(
        (step) =>
          step.timeoutHours !== ""
          && (Number(step.timeoutHours) <= 0 || Number(step.timeoutHours) > 2160),
      )
    ) {
      return "处理时限必须在 1 到 2160 小时之间";
    }
    return "";
  }

  async function save(event) {
    event.preventDefault();
    const validationError = validateEditor();
    if (validationError) {
      setError(validationError);
      return;
    }
    setBusy("save");
    setError("");
    try {
      const payload = editorPayload(editing);
      if (creating) {
        await onCreate(payload);
      } else {
        await onUpdate(editing.id, payload);
      }
      setEditing(null);
      setCreating(false);
    } catch (err) {
      setError(err.message || "审批模板无法保存。");
    } finally {
      setBusy("");
    }
  }

  async function testMatch() {
    const validationError = validateEditor();
    if (validationError) {
      setError(validationError);
      return;
    }
    if (!previewContractId) {
      setError("请选择一份历史合同进行测试");
      return;
    }
    setBusy("preview");
    setError("");
    try {
      setPreviewResult(
        await onPreview({
          ...editorPayload(editing),
          contract_id: previewContractId,
          template_id: editing.id || null,
        }),
      );
    } catch (err) {
      setError(err.message || "匹配测试失败。");
    } finally {
      setBusy("");
    }
  }

  return (
    <div className="admin-page approval-template-page page-enter">
      <section className="page-command">
        <div>
          <span className="eyebrow">APPROVAL ROUTING</span>
          <h1>审批流程</h1>
          <p>用条件卡片和审批步骤配置流程；保存前可以用历史合同测试实际匹配结果。</p>
        </div>
        <button type="button" className="button button-primary" onClick={beginCreate}>
          <Plus size={17} /> 新建模板
        </button>
      </section>
      <div className="admin-toolbar">
        <div className="segmented-control">
          {TYPE_ORDER.map((item) => (
            <button
              type="button"
              key={item}
              className={type === item ? "active" : ""}
              onClick={() => {
                setType(item);
                setEditing(null);
              }}
            >
              {TYPE_LABELS[item]}
              <span>{templates.filter((template) => template.contract_type === item).length}</span>
            </button>
          ))}
        </div>
        <div className="rule-publish-state">
          <GitBranch size={16} />
          <span>按优先级从上到下匹配</span>
        </div>
      </div>
      {loading ? (
        <LoadingBlock label="正在载入审批模板" />
      ) : visible.length === 0 ? (
        <EmptyState icon={GitBranch} title="当前合同类型暂无审批模板" />
      ) : (
        <div className="approval-template-grid">
          {visible.map((template) => (
            <button
              type="button"
              className={`approval-template-card ${template.active ? "" : "inactive"}`}
              key={template.id}
              onClick={() => beginEdit(template)}
            >
              <header>
                <TypeBadge type={template.contract_type} />
                <span>{template.active ? "启用" : "停用"}</span>
              </header>
              <strong>{template.name}</strong>
              <p>{conditionSummary(template.conditions)}</p>
              <div className="approval-template-route">
                {template.steps.map((step, index) => (
                  <span key={`${template.id}-${step.role}-${index}`}>
                    {roleLabel(step.role)}
                    {index < template.steps.length - 1 && <ChevronRight size={11} />}
                  </span>
                ))}
              </div>
              <footer>
                <span>{PRIORITY_OPTIONS.find((item) => item.value === template.priority)?.label || `优先级 ${template.priority}`}</span>
                <small>点击编辑</small>
              </footer>
            </button>
          ))}
        </div>
      )}

      <Modal
        open={Boolean(editing)}
        onClose={busy ? () => {} : () => { setEditing(null); setCreating(false); }}
        title={creating ? "新建审批模板" : editing?.name}
        eyebrow={creating ? `${TYPE_LABELS[type]} · NEW TEMPLATE` : "EDIT APPROVAL TEMPLATE"}
        width="wide"
      >
        {editing && (
          <form className="dialog-form approval-template-form" onSubmit={save}>
            <section className="template-form-section">
              <header className="template-form-heading">
                <span><Workflow size={17} /></span>
                <div>
                  <strong>模板信息</strong>
                  <small>名称、匹配顺序和启用状态</small>
                </div>
                <button
                  type="button"
                  role="switch"
                  aria-checked={editing.active}
                  className={`template-switch ${editing.active ? "active" : ""}`}
                  onClick={() => setEditing({ ...editing, active: !editing.active })}
                  title={editing.active ? "点击停用模板" : "点击启用模板"}
                >
                  <span className="template-toggle-track"><i /></span>
                  <span className="template-toggle-copy">
                    <strong>{editing.active ? "已启用" : "已停用"}</strong>
                    <small>{editing.active ? "参与审批匹配" : "保存后不参与匹配"}</small>
                  </span>
                </button>
              </header>
              <div className="form-grid two template-meta-grid">
                <label className="form-field">
                  <span>模板名称</span>
                  <input
                    value={editing.name}
                    onChange={(event) => setEditing({ ...editing, name: event.target.value })}
                    placeholder="例如：保密协议高风险审批"
                    required
                  />
                </label>
                <div className="form-field">
                  <span>匹配顺序</span>
                  <SelectMenu
                    value={editing.priority}
                    onChange={(value) => {
                      setEditing({ ...editing, priority: Number(value) });
                      setPreviewResult(null);
                    }}
                    options={PRIORITY_OPTIONS}
                    ariaLabel="匹配顺序"
                  />
                </div>
              </div>
            </section>

            <section className="template-form-section">
              <header className="template-form-heading">
                <span><Filter size={17} /></span>
                <div>
                  <strong>适用条件</strong>
                  <small>决定哪些合同会使用这套审批流程</small>
                </div>
              </header>
              <div className="template-condition-mode">
                <button
                  type="button"
                  className={editing.conditionMode === "all" ? "active" : ""}
                  onClick={() => {
                    setEditing({ ...editing, conditionMode: "all" });
                    setPreviewResult(null);
                  }}
                >
                  全部合同
                </button>
                <button
                  type="button"
                  className={editing.conditionMode === "conditional" ? "active" : ""}
                  onClick={() => {
                    setEditing({ ...editing, conditionMode: "conditional" });
                    setPreviewResult(null);
                  }}
                >
                  满足指定条件
                </button>
              </div>
              {editing.conditionMode === "conditional" && (
                <div className="template-condition-panel">
                  <div className="template-risk-picker">
                    <span>风险等级</span>
                    <div>
                      {APPROVAL_RISKS.map((risk) => {
                        const active = editing.riskLevels.includes(risk.id);
                        return (
                          <button
                            type="button"
                            key={risk.id}
                            className={active ? "active" : ""}
                            onClick={() => {
                              setEditing({
                                ...editing,
                                riskLevels: active
                                  ? editing.riskLevels.filter((item) => item !== risk.id)
                                  : [...editing.riskLevels, risk.id],
                              });
                              setPreviewResult(null);
                            }}
                          >
                            {active && <CheckCircle2 size={13} />}
                            {risk.label}
                          </button>
                        );
                      })}
                    </div>
                    <small>不选择风险等级表示不限制风险。</small>
                  </div>
                  <div className="template-amount-range">
                    <label className="form-field">
                      <span>合同金额下限</span>
                      <div className="template-unit-input">
                        <input
                          type="number"
                          min="0"
                          value={editing.amountGte}
                          onChange={(event) => {
                            setEditing({ ...editing, amountGte: event.target.value });
                            setPreviewResult(null);
                          }}
                          placeholder="不限制"
                        />
                        <em>元</em>
                      </div>
                    </label>
                    <span className="template-range-divider">至</span>
                    <label className="form-field">
                      <span>合同金额上限</span>
                      <div className="template-unit-input">
                        <input
                          type="number"
                          min="0"
                          value={editing.amountLt}
                          onChange={(event) => {
                            setEditing({ ...editing, amountLt: event.target.value });
                            setPreviewResult(null);
                          }}
                          placeholder="不限制"
                        />
                        <em>元</em>
                      </div>
                    </label>
                  </div>
                </div>
              )}
            </section>

            <section className="template-form-section">
              <header className="template-form-heading">
                <span><Users size={17} /></span>
                <div>
                  <strong>审批步骤</strong>
                  <small>按顺序串行流转，可设置指定审批人和超时升级</small>
                </div>
              </header>
              <div className="template-step-list">
                {editing.steps.map((step, index) => {
                  const stepUsers = users.filter((user) => user.role === step.role);
                  return (
                    <article className="template-step-card" key={`${index}-${step.role}`}>
                      <div className="template-step-marker">
                        <span>{index + 1}</span>
                        {index < editing.steps.length - 1 && <i />}
                      </div>
                      <div className="template-step-body">
                        <header>
                          <strong>第 {index + 1} 步 · {roleLabel(step.role)}</strong>
                          <div className="template-step-actions">
                            <button type="button" onClick={() => moveStep(index, -1)} disabled={index === 0} aria-label="上移审批步骤">
                              <ArrowUp size={14} />
                            </button>
                            <button type="button" onClick={() => moveStep(index, 1)} disabled={index === editing.steps.length - 1} aria-label="下移审批步骤">
                              <ArrowDown size={14} />
                            </button>
                            <button type="button" onClick={() => removeStep(index)} disabled={editing.steps.length === 1} aria-label="删除审批步骤">
                              <Trash2 size={14} />
                            </button>
                          </div>
                        </header>
                        <div className="form-grid two">
                          <div className="form-field">
                            <span>审批人组</span>
                            <SelectMenu
                              value={step.role}
                              onChange={(value) => updateStep(index, {
                                role: value,
                                userId: "",
                              })}
                              options={APPROVAL_ROLES.map((role) => ({
                                value: role.id,
                                label: role.label,
                                hint: role.hint,
                                disabled: editing.steps.some(
                                  (item, itemIndex) =>
                                    itemIndex !== index && item.role === role.id,
                                ),
                              }))}
                              ariaLabel={`第 ${index + 1} 步审批人组`}
                            />
                          </div>
                          <div className="form-field">
                            <span>指定审批人</span>
                            <SelectMenu
                              value={step.userId}
                              onChange={(value) => updateStep(index, { userId: value })}
                              options={[
                                {
                                  value: "",
                                  label: "自动分配",
                                  hint: "从该审批组中选择可用成员",
                                },
                                ...stepUsers.map((user) => ({
                                  value: user.id,
                                  label: user.name,
                                  hint: user.title,
                                })),
                              ]}
                              ariaLabel={`第 ${index + 1} 步指定审批人`}
                            />
                          </div>
                          <label className="form-field">
                            <span>处理时限</span>
                            <div className="template-unit-input">
                              <input
                                type="number"
                                min="1"
                                max="2160"
                                value={step.timeoutHours}
                                onChange={(event) => updateStep(index, { timeoutHours: event.target.value })}
                              />
                              <em>小时</em>
                            </div>
                          </label>
                          <div className="form-field">
                            <span>超时升级给</span>
                            <SelectMenu
                              value={step.escalationUserId}
                              onChange={(value) => updateStep(index, { escalationUserId: value })}
                              options={[
                                {
                                  value: "",
                                  label: "自动选择法务主管",
                                  hint: "优先使用当前可用的法务主管",
                                },
                                ...escalationUsers.map((user) => ({
                                  value: user.id,
                                  label: user.name,
                                  hint: user.title,
                                })),
                              ]}
                              ariaLabel={`第 ${index + 1} 步超时升级审批人`}
                            />
                          </div>
                        </div>
                        <div className="template-step-note">
                          <Clock3 size={13} />
                          超时只会发送提醒并升级审批人，不会自动批准合同。
                        </div>
                      </div>
                    </article>
                  );
                })}
              </div>
              <button type="button" className="template-add-step" onClick={addStep}>
                <Plus size={15} /> 添加审批步骤
              </button>
            </section>

            <section className="template-preview-panel">
              <header>
                <span><GitBranch size={16} /></span>
                <div>
                  <strong>流程预览</strong>
                  <small>{flowSentence(editing)}</small>
                </div>
              </header>
              <div className="template-preview-test">
                <div className="form-field">
                  <span>用历史合同测试</span>
                  <SelectMenu
                    value={previewContractId}
                    onChange={(value) => {
                      setPreviewContractId(value);
                      setPreviewResult(null);
                    }}
                    placeholder={`选择一份${TYPE_LABELS[editing.contract_type]}`}
                    options={typeContracts.map((contract) => ({
                      value: contract.id,
                      label: contract.title,
                      hint: [
                        contract.risk_level,
                        contract.amount
                          ? `${Number(contract.amount).toLocaleString("zh-CN")} 元`
                          : "金额未识别",
                      ].join(" · "),
                    }))}
                    disabled={!typeContracts.length}
                    ariaLabel="选择用于匹配测试的历史合同"
                  />
                </div>
                <button type="button" className="button button-secondary" onClick={testMatch} disabled={busy === "preview" || !typeContracts.length}>
                  {busy === "preview" ? <LoaderCircle size={15} className="spin" /> : <TestTube2 size={15} />}
                  测试匹配
                </button>
              </div>
              {!typeContracts.length && <p className="template-empty-hint">当前列表中没有该类型的合同可供测试。</p>}
              {previewResult && (
                <div className={`template-test-result ${previewResult.would_be_selected ? "pass" : "warn"}`}>
                  {previewResult.would_be_selected ? <CheckCircle2 size={17} /> : <AlertTriangle size={17} />}
                  <div>
                    <strong>{previewResult.would_be_selected ? "保存后会命中该合同" : "保存后不会由该模板审批"}</strong>
                    <p>{previewResult.reason}</p>
                    {previewResult.selected_template && (
                      <small>
                        实际会使用：{previewResult.selected_template.name}
                        {previewResult.selected_template.source === "candidate" ? "（当前模板）" : ""}
                      </small>
                    )}
                  </div>
                </div>
              )}
            </section>

            {error && <div className="form-error"><AlertTriangle size={16} />{error}</div>}
            <div className="dialog-actions template-modal-actions">
              <button type="button" className="button button-ghost" onClick={() => { setEditing(null); setCreating(false); }} disabled={Boolean(busy)}>取消</button>
              <button type="submit" className="button button-primary" disabled={Boolean(busy)}>
                {busy === "save" ? <LoaderCircle size={16} className="spin" /> : <Save size={16} />}
                保存模板
              </button>
            </div>
          </form>
        )}
      </Modal>
    </div>
  );
}
