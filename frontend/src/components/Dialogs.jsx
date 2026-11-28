import { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  FileText,
  FileUp,
  GitPullRequestArrow,
  LoaderCircle,
  RotateCcw,
  UploadCloud,
  XCircle,
} from "lucide-react";
import { DECISION_LABELS, RISK_STATUS_LABELS } from "../lib/format";
import { Modal, SelectMenu } from "./UI";

const DEFAULT_MAX_UPLOAD_MB = 20;
const CONTRACT_TYPE_OPTIONS = [
  { value: "auto", label: "自动识别", hint: "根据合同内容判断类型" },
  { value: "NDA", label: "保密协议 NDA", hint: "保密义务与信息使用范围" },
  { value: "PROCUREMENT", label: "采购合同", hint: "采购、交付与付款条款" },
  { value: "SERVICE", label: "服务合同", hint: "服务范围、验收与责任" },
];

export function UploadDialog({
  open,
  onClose,
  onSubmit,
  mode = "create",
  contract,
  maxUploadMb = DEFAULT_MAX_UPLOAD_MB,
}) {
  const [title, setTitle] = useState("");
  const [contractType, setContractType] = useState("auto");
  const [file, setFile] = useState(null);
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const inputRef = useRef(null);
  const maxUploadBytes = maxUploadMb * 1024 * 1024;

  useEffect(() => {
    if (!open) return;
    setTitle("");
    setContractType(contract?.contract_type || "auto");
    setFile(null);
    setError("");
    setBusy(false);
  }, [open, contract?.contract_type]);

  function chooseFile(candidate) {
    if (!candidate) return;
    const valid = /\.(pdf|docx)$/i.test(candidate.name);
    if (!valid) {
      setFile(null);
      if (inputRef.current) inputRef.current.value = "";
      setError("仅支持 PDF 与 DOCX 文件。");
      return;
    }
    if (candidate.size > maxUploadBytes) {
      setFile(null);
      if (inputRef.current) inputRef.current.value = "";
      setError(`文件大小不能超过 ${maxUploadMb} MB。`);
      return;
    }
    setFile(candidate);
    setError("");
  }

  async function handleSubmit(event) {
    event.preventDefault();
    if (!file) {
      setError("请选择需要上传的合同文件。");
      return;
    }
    if (file.size > maxUploadBytes) {
      setError(`文件大小不能超过 ${maxUploadMb} MB。`);
      return;
    }
    setBusy(true);
    setError("");
    try {
      await onSubmit({ title, contractType, file });
      onClose();
    } catch (err) {
      setError(err.message || "上传失败，请稍后重试。");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal
      open={open}
      onClose={busy ? () => {} : onClose}
      title={mode === "revision" ? "上传修订版本" : "上传合同"}
      eyebrow={mode === "revision" ? `NEW VERSION · 当前 v${contract?.latest_version_no}` : "NEW CONTRACT"}
      width="wide"
    >
      <form className="dialog-form" onSubmit={handleSubmit}>
        {mode === "create" && (
          <label className="form-field">
            <span>合同名称</span>
            <input
              type="text"
              value={title}
              onChange={(event) => setTitle(event.target.value)}
              placeholder="不填写时使用文件名"
              maxLength={240}
            />
          </label>
        )}

        <label className="form-field">
          <span>合同类型</span>
          <SelectMenu
            value={contractType}
            onChange={setContractType}
            options={CONTRACT_TYPE_OPTIONS}
            ariaLabel="合同类型"
          />
        </label>

        <button
          type="button"
          className={`drop-zone ${dragging ? "dragging" : ""} ${file ? "has-file" : ""}`}
          onClick={() => inputRef.current?.click()}
          onDragOver={(event) => {
            event.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(event) => {
            event.preventDefault();
            setDragging(false);
            chooseFile(event.dataTransfer.files?.[0]);
          }}
        >
          {file ? (
            <>
              <span className="drop-icon file-ready"><FileText size={24} /></span>
              <span>
                <strong>{file.name}</strong>
                <small>{Math.ceil(file.size / 1024)} KB · 点击可重新选择</small>
              </span>
            </>
          ) : (
            <>
              <span className="drop-icon"><UploadCloud size={25} /></span>
              <span>
                <strong>拖入合同，或点击选择文件</strong>
                <small>支持文字型 PDF 与 DOCX，单文件不超过 {maxUploadMb} MB</small>
              </span>
            </>
          )}
        </button>
        <input
          ref={inputRef}
          type="file"
          accept=".pdf,.docx"
          className="visually-hidden"
          onChange={(event) => chooseFile(event.target.files?.[0])}
        />

        {error && <div className="form-error"><AlertTriangle size={16} />{error}</div>}

        <div className="dialog-actions">
          <button type="button" className="button button-ghost" onClick={onClose} disabled={busy}>
            取消
          </button>
          <button type="submit" className="button button-primary" disabled={busy || !file}>
            {busy ? <LoaderCircle size={17} className="spin" /> : <FileUp size={17} />}
            {busy ? "正在解析与审阅" : mode === "revision" ? "上传并重新审阅" : "上传并开始审阅"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

export function CommentDialog({
  open,
  onClose,
  title,
  eyebrow,
  description,
  submitLabel,
  tone = "primary",
  initialComment = "",
  onSubmit,
}) {
  const [comment, setComment] = useState(initialComment);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!open) return;
    setComment(initialComment);
    setError("");
    setBusy(false);
  }, [open, initialComment]);

  async function handleSubmit(event) {
    event.preventDefault();
    if (comment.trim().length < 2) {
      setError("请填写至少 2 个字符的审阅意见。");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await onSubmit(comment.trim());
      onClose();
    } catch (err) {
      setError(err.message || "操作失败。");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal open={open} onClose={busy ? () => {} : onClose} title={title} eyebrow={eyebrow}>
      <form className="dialog-form" onSubmit={handleSubmit}>
        {description && <p className="dialog-description">{description}</p>}
        <label className="form-field">
          <span>审阅意见</span>
          <textarea
            rows={5}
            value={comment}
            onChange={(event) => setComment(event.target.value)}
            placeholder="记录判断依据、需修订内容或放行理由"
            maxLength={2000}
            autoFocus
          />
          <small>{comment.length} / 2000</small>
        </label>
        {error && <div className="form-error"><AlertTriangle size={16} />{error}</div>}
        <div className="dialog-actions">
          <button type="button" className="button button-ghost" onClick={onClose} disabled={busy}>
            取消
          </button>
          <button type="submit" className={`button button-${tone}`} disabled={busy}>
            {busy ? <LoaderCircle size={17} className="spin" /> : <GitPullRequestArrow size={17} />}
            {busy ? "正在记录" : submitLabel}
          </button>
        </div>
      </form>
    </Modal>
  );
}

export function RiskDialog({ open, onClose, risk, status, onSubmit }) {
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!open) return;
    setNote("");
    setError("");
    setBusy(false);
  }, [open]);

  async function handleSubmit(event) {
    event.preventDefault();
    if (note.trim().length < 2) {
      setError("请记录风险处置依据。");
      return;
    }
    setBusy(true);
    try {
      await onSubmit(status, note.trim());
      onClose();
    } catch (err) {
      setError(err.message || "风险状态更新失败。");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal open={open} onClose={busy ? () => {} : onClose} title="记录风险处置" eyebrow={risk?.rule_code}>
      <form className="dialog-form" onSubmit={handleSubmit}>
        <div className="risk-dialog-context">
          <span>{risk?.title}</span>
          <strong>{RISK_STATUS_LABELS[status]}</strong>
        </div>
        <label className="form-field">
          <span>处置说明</span>
          <textarea
            rows={4}
            value={note}
            onChange={(event) => setNote(event.target.value)}
            placeholder="说明接受、缓解或排除该风险的理由和证据"
            maxLength={2000}
            autoFocus
          />
          <small>{note.length} / 2000</small>
        </label>
        {error && <div className="form-error"><AlertTriangle size={16} />{error}</div>}
        <div className="dialog-actions">
          <button type="button" className="button button-ghost" onClick={onClose} disabled={busy}>
            取消
          </button>
          <button type="submit" className="button button-primary" disabled={busy}>
            {busy ? <LoaderCircle size={17} className="spin" /> : <CheckCircle2 size={17} />}
            {busy ? "正在记录" : "确认处置"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

export function decisionDialogCopy(decision) {
  if (decision === "APPROVED") {
    return {
      title: "批准合同",
      description: "批准表示当前修订版本完成人工审阅。系统会保留版本、风险处置与审批意见。",
      submitLabel: DECISION_LABELS[decision],
      tone: "approve",
      icon: CheckCircle2,
    };
  }
  if (decision === "RETURNED") {
    return {
      title: "退回修订",
      description: "合同将回到提交人处，并建立待修订状态；新版本上传后需要重新提交审批。",
      submitLabel: DECISION_LABELS[decision],
      tone: "return",
      icon: RotateCcw,
    };
  }
  return {
    title: "拒绝合同",
    description: "拒绝将结束本轮审批。请完整记录拒绝理由，便于后续审计。",
    submitLabel: DECISION_LABELS[decision],
    tone: "reject",
    icon: XCircle,
  };
}
