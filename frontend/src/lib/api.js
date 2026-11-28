const API_ROOT = "/api";
const CSRF_COOKIE = "contract_review_csrf";

class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function csrfToken() {
  const entry = document.cookie
    .split(";")
    .map((item) => item.trim())
    .find((item) => item.startsWith(`${CSRF_COOKIE}=`));
  return entry ? decodeURIComponent(entry.slice(CSRF_COOKIE.length + 1)) : "";
}

function notifyUnauthorized(path) {
  if (path === "/auth/login" || typeof window === "undefined") return;
  window.dispatchEvent(new CustomEvent("contract-review:unauthorized"));
}

async function fetchWithCsrf(path, { method = "GET", body, formData } = {}) {
  const headers = {};
  let payload = body;
  if (body && !(body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  if (formData) payload = formData;
  const mutating = !["GET", "HEAD", "OPTIONS"].includes(method);
  if (mutating && csrfToken()) headers["X-CSRF-Token"] = csrfToken();
  let response = await fetch(`${API_ROOT}${path}`, {
    method,
    headers,
    credentials: "same-origin",
    body: payload,
  });
  if (response.status === 403 && mutating) {
    const refresh = await fetch(`${API_ROOT}/auth/csrf`, {
      credentials: "same-origin",
    });
    if (refresh.ok) {
      const data = await refresh.json();
      headers["X-CSRF-Token"] = data.csrf_token;
      response = await fetch(`${API_ROOT}${path}`, {
        method,
        headers,
        credentials: "same-origin",
        body: payload,
      });
    }
  }
  return response;
}

async function request(path, options) {
  const response = await fetchWithCsrf(path, options);
  if (!response.ok) {
    if (response.status === 401) notifyUnauthorized(path);
    let detail = `请求失败 (${response.status})`;
    try {
      const data = await response.json();
      detail = Array.isArray(data.detail)
        ? data.detail.map((item) => item.msg).join("；")
        : data.detail || detail;
    } catch {
      // Keep status-based message for non-JSON responses.
    }
    throw new ApiError(detail, response.status);
  }
  if (response.status === 204) return null;
  return response.json();
}

async function download(path, fallbackName) {
  const response = await fetch(`${API_ROOT}${path}`, {
    credentials: "same-origin",
  });
  if (!response.ok) {
    if (response.status === 401) notifyUnauthorized(path);
    let detail = `导出失败 (${response.status})`;
    try {
      const data = await response.json();
      detail = data.detail || detail;
    } catch {
      // Ignore malformed error bodies.
    }
    throw new ApiError(detail, response.status);
  }
  const disposition = response.headers.get("content-disposition") || "";
  const encoded = disposition.match(/filename\*=UTF-8''([^;]+)/i)?.[1];
  const plain = disposition.match(/filename="?([^";]+)"?/i)?.[1];
  const filename = encoded ? decodeURIComponent(encoded) : plain || fallbackName;
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
  return filename;
}

export const api = {
  me: () => request("/auth/me"),
  login: (email, password) =>
    request("/auth/login", { method: "POST", body: { email, password } }),
  forgotPassword: (email) =>
    request("/auth/password/forgot", { method: "POST", body: { email } }),
  resetPassword: (token, newPassword) =>
    request("/auth/password/reset", {
      method: "POST",
      body: { token, new_password: newPassword },
    }),
  ssoStatus: () => request("/auth/sso/status"),
  sessions: () => request("/auth/sessions"),
  revokeSession: (id) =>
    request(`/auth/sessions/${id}/revoke`, { method: "POST" }),
  revokeOtherSessions: () =>
    request("/auth/sessions/revoke-others", { method: "POST" }),
  logout: () => request("/auth/logout", { method: "POST" }),
  changePassword: (currentPassword, newPassword) =>
    request("/auth/change-password", {
      method: "POST",
      body: { current_password: currentPassword, new_password: newPassword },
    }),
  users: () => request("/users"),
  systemConfig: () => request("/system/config"),
  contractSummary: () => request("/contracts/summary"),
  searchContracts: (params = {}) => {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([key, value]) => {
      if (value !== "" && value !== null && value !== undefined) {
        query.set(key, value);
      }
    });
    return request(`/contracts/search?${query.toString()}`);
  },
  contract: (id) => request(`/contracts/${id}`),
  ruleSets: () => request("/rule-sets"),
  approvalTemplates: () => request("/admin/approval-templates"),
  createApprovalTemplate: (payload) =>
    request("/admin/approval-templates", { method: "POST", body: payload }),
  previewApprovalTemplate: (payload) =>
    request("/admin/approval-templates/preview", {
      method: "POST",
      body: payload,
    }),
  updateApprovalTemplate: (id, changes) =>
    request(`/admin/approval-templates/${id}`, {
      method: "PATCH",
      body: changes,
    }),
  audit: () => request("/audit-events?limit=300"),
  notifications: (unreadOnly = false) =>
    request(`/notifications?unread_only=${unreadOnly}&limit=60`),
  markNotificationRead: (id) =>
    request(`/notifications/${id}/read`, { method: "POST" }),
  markAllNotificationsRead: () =>
    request("/notifications/read-all", { method: "POST" }),
  latestEvaluation: () => request("/evaluations/latest"),
  uploadContract: ({ title, contractType, file }) => {
    const formData = new FormData();
    formData.append("title", title);
    formData.append("contract_type_hint", contractType);
    formData.append("file", file);
    return request("/contracts", { method: "POST", formData });
  },
  uploadVersion: (id, { title, contractType, file }) => {
    const formData = new FormData();
    formData.append("title", title || "");
    formData.append("contract_type_hint", contractType);
    formData.append("file", file);
    return request(`/contracts/${id}/versions`, { method: "POST", formData });
  },
  submit: (id, { comment, assignedLegalId, dueAt }) =>
    request(`/contracts/${id}/submit`, {
      method: "POST",
      body: {
        comment,
        assigned_legal_id: assignedLegalId || null,
        due_at: dueAt || null,
      },
    }),
  decide: (id, decision, comment) =>
    request(`/contracts/${id}/approvals`, {
      method: "POST",
      body: { decision, comment },
    }),
  assign: (id, assignedLegalId, dueAt) =>
    request(`/contracts/${id}/assignment`, {
      method: "PATCH",
      body: { assigned_legal_id: assignedLegalId, due_at: dueAt || null },
    }),
  remind: (id, message) =>
    request(`/contracts/${id}/remind`, {
      method: "POST",
      body: { message },
    }),
  transferApproval: (id, stepId, targetUserId, note) =>
    request(`/contracts/${id}/approval-steps/${stepId}/transfer`, {
      method: "POST",
      body: { target_user_id: targetUserId, note },
    }),
  retryProcessing: (id, jobId) =>
    request(`/contracts/${id}/processing/${jobId}/retry`, { method: "POST" }),
  updateRisk: (contractId, riskId, status, note) =>
    request(`/contracts/${contractId}/risks/${riskId}`, {
      method: "PATCH",
      body: { status, note },
    }),
  compare: (id, versionNo) =>
    request(`/contracts/${id}/versions/${versionNo}/comparison`),
  downloadOriginal: (id, versionNo, filename) =>
    download(`/contracts/${id}/versions/${versionNo}/file`, filename),
  exportReport: (id, kind, format) =>
    download(
      `/contracts/${id}/reports/${kind}?output_format=${format}`,
      `${kind}-${id}.${format}`,
    ),
  createRuleDraft: (contractType, { baseVersionId, name, notes }) =>
    request(`/rule-sets/${contractType}/drafts`, {
      method: "POST",
      body: { base_version_id: baseVersionId, name, notes },
    }),
  updateRuleDraft: (versionId, changes) =>
    request(`/rule-sets/versions/${versionId}`, {
      method: "PATCH",
      body: changes,
    }),
  simulateRuleDraft: (versionId, contractIds = []) =>
    request(`/rule-sets/versions/${versionId}/simulate`, {
      method: "POST",
      body: { contract_ids: contractIds },
    }),
  publishRuleDraft: (versionId, notes = "") =>
    request(`/rule-sets/versions/${versionId}/publish`, {
      method: "POST",
      body: { notes },
    }),
  runEvaluation: (dataset = "pilot-redacted-200.json") =>
    request("/evaluations/run", {
      method: "POST",
      body: { dataset },
    }),
};

export { ApiError };
