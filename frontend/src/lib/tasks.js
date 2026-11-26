export const ACTIVE_PROCESSING_STATUSES = new Set([
  "QUEUED",
  "PARSING",
  "EXTRACTING",
  "OCR",
  "OCR_COMPLETE",
  "CHECKING",
]);

export function isProcessing(contract) {
  return ACTIVE_PROCESSING_STATUSES.has(contract?.processing_status);
}

export function isProcessingFailed(contract) {
  return contract?.processing_status === "FAILED";
}

export function isQueueItem(contract, user) {
  if (!user) return false;
  if (user.role === "submitter") {
    return contract.status === "CHANGES_REQUESTED";
  }
  return (
    contract.status === "PENDING_REVIEW" &&
    (user.role === "admin" ||
      user.role === "legal_lead" ||
      contract.current_step_assignee?.id === user.id ||
      contract.current_step_role === user.role)
  );
}

export function queueContracts(contracts, user) {
  return contracts.filter((contract) => isQueueItem(contract, user));
}
