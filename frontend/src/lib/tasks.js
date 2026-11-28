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
