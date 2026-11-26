export const ROLE_LABELS = {
  submitter: "提交人",
  legal: "法务",
  legal_lead: "法务主管",
  finance: "财务",
  admin: "管理员",
};

export const TYPE_LABELS = {
  NDA: "保密协议",
  PROCUREMENT: "采购合同",
  SERVICE: "服务合同",
};

export const STATUS_LABELS = {
  DRAFT: "待提交",
  PENDING_REVIEW: "审阅中",
  APPROVED: "已批准",
  REJECTED: "已拒绝",
  CHANGES_REQUESTED: "待修订",
  PROCESSING: "处理中",
};

export const RISK_LABELS = {
  HIGH: "高风险",
  MEDIUM: "中风险",
  LOW: "低风险",
  CLEAR: "无拦截项",
};

export const RISK_STATUS_LABELS = {
  OPEN: "待处理",
  ACCEPTED: "已接受",
  MITIGATED: "已缓解",
  DISMISSED: "已排除",
};

export const DECISION_LABELS = {
  APPROVED: "批准",
  REJECTED: "拒绝",
  RETURNED: "退回修订",
};

export const ACTION_LABELS = {
  CONTRACT_UPLOADED: "合同上传",
  VERSION_UPLOADED: "版本上传",
  APPROVAL_SUBMITTED: "提交审批",
  APPROVAL_APPROVED: "审批通过",
  APPROVAL_REJECTED: "审批拒绝",
  APPROVAL_RETURNED: "退回修订",
  RISK_STATUS_UPDATED: "风险处理",
  RULE_UPDATED: "规则更新",
  EVALUATION_RUN: "离线评测",
  VERSION_ANALYZED: "异步审阅完成",
  LEGAL_ASSIGNED: "法务指派",
  APPROVAL_REMINDED: "审批催办",
  REPORT_EXPORTED: "报告导出",
  RULE_SET_DRAFT_CREATED: "规则草稿创建",
  RULE_SET_DRAFT_UPDATED: "规则草稿更新",
  RULE_SET_SIMULATED: "历史合同模拟",
  RULE_SET_PUBLISHED: "规则集发布",
};

export function formatDate(value, withTime = false) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    ...(withTime ? { hour: "2-digit", minute: "2-digit" } : {}),
  }).format(date);
}

export function formatRelative(value) {
  if (!value) return "—";
  const diff = Date.now() - new Date(value).getTime();
  if (diff < 60_000) return "刚刚";
  if (diff < 3_600_000) return `${Math.floor(diff / 60_000)} 分钟前`;
  if (diff < 86_400_000) return `${Math.floor(diff / 3_600_000)} 小时前`;
  if (diff < 604_800_000) return `${Math.floor(diff / 86_400_000)} 天前`;
  return formatDate(value);
}

export function formatAmount(amount, currency) {
  if (amount == null) return "未识别";
  try {
    return new Intl.NumberFormat("zh-CN", {
      style: "currency",
      currency: currency || "CNY",
      maximumFractionDigits: 0,
    }).format(amount);
  } catch {
    return `${currency || "CNY"} ${Number(amount).toLocaleString("zh-CN")}`;
  }
}

export function fileSize(bytes) {
  if (!bytes) return "0 KB";
  if (bytes < 1024 * 1024) return `${Math.ceil(bytes / 1024)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export function initials(name) {
  return (name || "?").slice(0, 1);
}
