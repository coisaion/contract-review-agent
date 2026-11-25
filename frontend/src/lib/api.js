const API_ROOT = "/api";

class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function request(path, { userId, method = "GET", body, formData } = {}) {
  const headers = { "X-User-Id": userId || "user-submitter" };
  let payload = body;
  if (body && !(body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  if (formData) {
    payload = formData;
  }
  const response = await fetch(`${API_ROOT}${path}`, {
    method,
    headers,
    body: payload,
  });
  if (!response.ok) {
    let detail = `请求失败 (${response.status})`;
    try {
      const data = await response.json();
      detail = Array.isArray(data.detail)
        ? data.detail.map((item) => item.msg).join("；")
        : data.detail || detail;
    } catch {
      // Keep the status-based message when the response is not JSON.
    }
    throw new ApiError(detail, response.status);
  }
  if (response.status === 204) return null;
  return response.json();
}

export const api = {
  users: (userId) => request("/users", { userId }),
  contracts: (userId) => request("/contracts", { userId }),
  contract: (userId, id) => request(`/contracts/${id}`, { userId }),
  rules: (userId) => request("/rules", { userId }),
  audit: (userId) => request("/audit-events?limit=300", { userId }),
  latestEvaluation: (userId) => request("/evaluations/latest", { userId }),
  uploadContract: (userId, { title, contractType, file }) => {
    const formData = new FormData();
    formData.append("title", title);
    formData.append("contract_type_hint", contractType);
    formData.append("file", file);
    return request("/contracts", { userId, method: "POST", formData });
  },
  uploadVersion: (userId, id, { title, contractType, file }) => {
    const formData = new FormData();
    formData.append("title", title || "");
    formData.append("contract_type_hint", contractType);
    formData.append("file", file);
    return request(`/contracts/${id}/versions`, {
      userId,
      method: "POST",
      formData,
    });
  },
  submit: (userId, id, comment) =>
    request(`/contracts/${id}/submit`, {
      userId,
      method: "POST",
      body: { comment },
    }),
  decide: (userId, id, decision, comment) =>
    request(`/contracts/${id}/approvals`, {
      userId,
      method: "POST",
      body: { decision, comment },
    }),
  updateRisk: (userId, contractId, riskId, status, note) =>
    request(`/contracts/${contractId}/risks/${riskId}`, {
      userId,
      method: "PATCH",
      body: { status, note },
    }),
  compare: (userId, id, versionNo) =>
    request(`/contracts/${id}/versions/${versionNo}/comparison`, { userId }),
  updateRule: (userId, id, changes) =>
    request(`/admin/rules/${id}`, {
      userId,
      method: "PATCH",
      body: changes,
    }),
  runEvaluation: (userId, dataset = "baseline.json") =>
    request("/evaluations/run", {
      userId,
      method: "POST",
      body: { dataset },
    }),
};

export { ApiError };
