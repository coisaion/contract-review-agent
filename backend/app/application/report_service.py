from __future__ import annotations

import re
import uuid
from datetime import datetime
from html import escape
from pathlib import Path

from docx import Document as DocxDocument
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.application.audit import record_audit
from app.application.serializers import approval_step_dict, risk_dict
from app.config import Settings
from app.models import Contract, ContractVersion, User, utc_now
from app.tools.comparison import compare_versions


TYPE_LABELS = {"NDA": "保密协议", "PROCUREMENT": "采购合同", "SERVICE": "服务合同"}
STATUS_LABELS = {
    "DRAFT": "待提交",
    "PENDING_REVIEW": "审批中",
    "APPROVED": "已批准",
    "REJECTED": "已拒绝",
    "CHANGES_REQUESTED": "待修订",
    "PROCESSING": "处理中",
}
SEVERITY_LABELS = {"HIGH": "高风险", "MEDIUM": "中风险", "LOW": "低风险"}
RISK_STATUS_LABELS = {
    "OPEN": "待处理",
    "ACCEPTED": "已接受",
    "MITIGATED": "已缓解",
    "DISMISSED": "已排除",
}
DECISION_LABELS = {"APPROVED": "批准", "REJECTED": "拒绝", "RETURNED": "退回"}


def _safe_name(value: str) -> str:
    cleaned = re.sub(r"[^\w\u4e00-\u9fff-]+", "-", value).strip("-")
    return cleaned[:70] or "contract"


def _display(value) -> str:
    if value in (None, ""):
        return "未识别"
    if isinstance(value, float):
        return f"{value:,.2f}"
    if isinstance(value, dict):
        return str(value)
    return str(value)


def _register_chinese_font() -> str:
    name = "STSong-Light"
    try:
        pdfmetrics.getFont(name)
    except KeyError:
        pdfmetrics.registerFont(UnicodeCIDFont(name))
    return name


class ReportService:
    def __init__(self, db, settings: Settings):
        self.db = db
        self.settings = settings

    def generate(
        self,
        *,
        contract: Contract,
        actor: User,
        kind: str,
        output_format: str,
    ) -> tuple[Path, str]:
        if kind not in {"review", "memo"}:
            raise ValueError("unknown report kind")
        if output_format not in {"pdf", "docx"}:
            raise ValueError("unknown report format")
        self.settings.export_dir.mkdir(parents=True, exist_ok=True)
        current = max(contract.versions, key=lambda item: item.version_no)
        previous = max(
            (item for item in contract.versions if item.version_no < current.version_no),
            key=lambda item: item.version_no,
            default=None,
        )
        comparison = compare_versions(previous, current) if kind == "memo" and previous else None
        token = uuid.uuid4().hex[:8]
        prefix = "审阅报告" if kind == "review" else "修订备忘录"
        filename = f"{_safe_name(contract.title)}-{prefix}-{token}.{output_format}"
        path = self.settings.export_dir / filename
        if output_format == "pdf":
            self._build_pdf(path, contract, current, kind, comparison)
        else:
            self._build_docx(path, contract, current, kind, comparison)
        record_audit(
            self.db,
            actor_id=actor.id,
            contract_id=contract.id,
            action="REPORT_EXPORTED",
            summary=f"导出{prefix}（{output_format.upper()}）",
            detail={
                "kind": kind,
                "format": output_format,
                "version_no": current.version_no,
                "filename": filename,
            },
        )
        self.db.commit()
        return path, filename

    def _build_pdf(
        self,
        path: Path,
        contract: Contract,
        version: ContractVersion,
        kind: str,
        comparison: dict | None,
    ) -> None:
        font = _register_chinese_font()
        document = SimpleDocTemplate(
            str(path),
            pagesize=A4,
            leftMargin=18 * mm,
            rightMargin=18 * mm,
            topMargin=18 * mm,
            bottomMargin=18 * mm,
            title=f"{contract.title} {'审阅报告' if kind == 'review' else '修订备忘录'}",
        )
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "ChineseTitle",
            parent=styles["Title"],
            fontName=font,
            fontSize=22,
            leading=30,
            alignment=TA_CENTER,
            textColor=colors.HexColor("#17231f"),
            spaceAfter=8,
        )
        subtitle_style = ParagraphStyle(
            "ChineseSubtitle",
            parent=styles["Normal"],
            fontName=font,
            fontSize=9,
            leading=14,
            alignment=TA_CENTER,
            textColor=colors.HexColor("#6e7872"),
            spaceAfter=18,
        )
        heading_style = ParagraphStyle(
            "ChineseHeading",
            parent=styles["Heading2"],
            fontName=font,
            fontSize=14,
            leading=20,
            textColor=colors.HexColor("#17231f"),
            spaceBefore=14,
            spaceAfter=7,
        )
        body_style = ParagraphStyle(
            "ChineseBody",
            parent=styles["BodyText"],
            fontName=font,
            fontSize=9,
            leading=15,
            textColor=colors.HexColor("#34443e"),
        )
        small_style = ParagraphStyle(
            "ChineseSmall",
            parent=body_style,
            fontSize=7.5,
            leading=12,
            textColor=colors.HexColor("#6e7872"),
        )
        story = [
            Paragraph(
                escape(f"{contract.title} {'审阅报告' if kind == 'review' else '修订备忘录'}"),
                title_style,
            ),
            Paragraph(
                escape(
                    f"{TYPE_LABELS.get(contract.contract_type, contract.contract_type)} · "
                    f"v{version.version_no} · 生成时间 {utc_now().astimezone().strftime('%Y-%m-%d %H:%M')}"
                ),
                subtitle_style,
            ),
        ]
        metadata = [
            ["合同相对方", contract.counterparty or "未识别"],
            ["合同金额", _display(contract.amount)],
            ["当前状态", STATUS_LABELS.get(contract.status, contract.status)],
            ["风险等级", SEVERITY_LABELS.get(contract.risk_level, contract.risk_level)],
            ["审批轮次", str(contract.approval_round)],
            ["原始文件", version.filename],
        ]
        story.extend(
            [
                Paragraph("基本信息", heading_style),
                self._pdf_table(metadata, font, small_style),
            ]
        )
        if kind == "review":
            story.append(Paragraph("关键字段", heading_style))
            field_rows = [
                [field.get("label", ""), _display(field.get("value")), str(field.get("page", ""))]
                for field in version.extracted_fields
            ]
            story.append(self._pdf_table([["字段", "识别结果", "页码"], *field_rows], font, small_style))
            story.append(Paragraph("风险与修改建议", heading_style))
            for index, risk in enumerate(
                sorted(version.risks, key=lambda item: (item.page, item.rule_code)),
                start=1,
            ):
                rows = [
                    ["风险", f"{index}. {risk.title}（{risk.rule_code}）"],
                    ["级别", SEVERITY_LABELS.get(risk.severity, risk.severity)],
                    ["状态", RISK_STATUS_LABELS.get(risk.status, risk.status)],
                    ["位置", f"第 {risk.page} 页 · {risk.clause_ref or '未关联条款'}"],
                    ["原文", risk.quote or "无原文引用"],
                    ["说明", risk.summary],
                    ["修改建议", risk.suggestion],
                    ["审批角色", risk.approver_role],
                ]
                story.append(self._pdf_table(rows, font, small_style))
                story.append(Spacer(1, 7))
                if risk.status_note:
                    story.append(Paragraph(escape(f"处置说明：{risk.status_note}"), small_style))
            story.append(Paragraph("人工审批记录", heading_style))
            approval_rows = [
                [
                    str(item.round_no),
                    item.reviewer.name if item.reviewer else "—",
                    DECISION_LABELS.get(item.decision, item.decision),
                    item.comment,
                ]
                for item in sorted(contract.approvals, key=lambda item: item.created_at)
            ]
            story.append(
                self._pdf_table(
                    [["轮次", "审批人", "结论", "意见"], *approval_rows]
                    if approval_rows
                    else [["轮次", "审批人", "结论", "意见"], ["—", "—", "尚无审批", "—"]],
                    font,
                    small_style,
                )
            )
        elif comparison:
            story.append(Paragraph("字段变化", heading_style))
            field_changes = comparison.get("fields", [])
            story.append(
                self._pdf_table(
                    [["字段", "上一版本", "当前版本"], *[
                        [item["label"], item["from"], item["to"]] for item in field_changes
                    ]]
                    if field_changes
                    else [["字段", "上一版本", "当前版本"], ["—", "无字段变化", "—"]],
                    font,
                    small_style,
                )
            )
            story.append(Paragraph("风险变化", heading_style))
            risk_rows = []
            for item in comparison["risks"]["resolved"]:
                risk_rows.append([item["rule_code"], item["title"], "已解除", item["severity"]])
            for item in comparison["risks"]["added"]:
                risk_rows.append([item["rule_code"], item["title"], "新增", item["severity"]])
            for item in comparison["risks"]["changed"]:
                risk_rows.append(
                    [
                        item["rule_code"],
                        item["title"],
                        f"{item['from_status']} → {item['to_status']}",
                        f"{item['from_severity']} → {item['to_severity']}",
                    ]
                )
            story.append(
                self._pdf_table(
                    [["规则", "风险", "变化", "级别"], *risk_rows]
                    if risk_rows
                    else [["规则", "风险", "变化", "级别"], ["—", "无风险变化", "—", "—"]],
                    font,
                    small_style,
                )
            )
            story.append(Paragraph("条款变化摘要", heading_style))
            clause_lines = []
            for item in comparison["clauses"]["modified"]:
                clause_lines.append(f"修改：{item['title']}（第 {item.get('page', 1)} 页）")
            for item in comparison["clauses"]["added"]:
                clause_lines.append(f"新增：{item['title']}（第 {item.get('page', 1)} 页）")
            for item in comparison["clauses"]["removed"]:
                clause_lines.append(f"删除：{item['title']}（第 {item.get('page', 1)} 页）")
            if not clause_lines:
                clause_lines.append("未识别到条款结构变化。")
            for line in clause_lines:
                story.append(Paragraph(escape(f"• {line}"), body_style))
            story.append(Paragraph("历次审批意见", heading_style))
            for approval in sorted(contract.approvals, key=lambda item: item.created_at, reverse=True):
                story.append(
                    Paragraph(
                        escape(
                            f"{approval.created_at.strftime('%Y-%m-%d %H:%M')} · "
                            f"{approval.reviewer.name if approval.reviewer else '—'} · "
                            f"{DECISION_LABELS.get(approval.decision, approval.decision)}：{approval.comment}"
                        ),
                        body_style,
                    )
                )
        story.extend(
            [
                Spacer(1, 14),
                Paragraph(
                    escape(
                        "说明：本报告由合同审阅 Agent 辅助生成，仅用于内部审阅与审批记录，不构成法律意见。"
                        "原始合同文件未被修改。"
                    ),
                    small_style,
                ),
            ]
        )
        document.build(story)

    def _pdf_table(self, rows: list[list[str]], font: str, style) -> Table:
        safe_rows = [
            [Paragraph(escape(str(cell or "—")), style) for cell in row]
            for row in rows
        ]
        table = Table(safe_rows, repeatRows=1, hAlign="LEFT")
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#183a34")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, -1), font),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#d9d5c9")),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f7f5ef")]),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        return table

    def _build_docx(
        self,
        path: Path,
        contract: Contract,
        version: ContractVersion,
        kind: str,
        comparison: dict | None,
    ) -> None:
        document = DocxDocument()
        section = document.sections[0]
        section.left_margin = Cm(2)
        section.right_margin = Cm(2)
        section.top_margin = Cm(1.8)
        section.bottom_margin = Cm(1.8)
        normal = document.styles["Normal"]
        normal.font.name = "Microsoft YaHei"
        normal.font.size = Pt(10)
        title = document.add_paragraph()
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = title.add_run(f"{contract.title} {'审阅报告' if kind == 'review' else '修订备忘录'}")
        run.bold = True
        run.font.size = Pt(20)
        subtitle = document.add_paragraph()
        subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
        subtitle.add_run(
            f"{TYPE_LABELS.get(contract.contract_type, contract.contract_type)} · "
            f"v{version.version_no} · {datetime.now().strftime('%Y-%m-%d %H:%M')}"
        ).font.size = Pt(9)
        document.add_heading("基本信息", level=1)
        self._docx_table(
            document,
            [
                ("合同相对方", contract.counterparty or "未识别"),
                ("合同金额", _display(contract.amount)),
                ("当前状态", STATUS_LABELS.get(contract.status, contract.status)),
                ("风险等级", SEVERITY_LABELS.get(contract.risk_level, contract.risk_level)),
                ("审批轮次", str(contract.approval_round)),
                ("原始文件", version.filename),
            ],
        )
        if kind == "review":
            document.add_heading("关键字段", level=1)
            self._docx_table(
                document,
                [
                    (
                        item.get("label", ""),
                        f"{_display(item.get('value'))}（第 {item.get('page', 1)} 页）",
                    )
                    for item in version.extracted_fields
                ],
            )
            document.add_heading("风险与修改建议", level=1)
            for index, risk in enumerate(
                sorted(version.risks, key=lambda item: (item.page, item.rule_code)),
                start=1,
            ):
                document.add_heading(f"{index}. {risk.title}", level=2)
                self._docx_table(
                    document,
                    [
                        ("规则", risk.rule_code),
                        ("级别", SEVERITY_LABELS.get(risk.severity, risk.severity)),
                        ("状态", RISK_STATUS_LABELS.get(risk.status, risk.status)),
                        ("页码", str(risk.page)),
                        ("原文", risk.quote or "无原文引用"),
                        ("说明", risk.summary),
                        ("修改建议", risk.suggestion),
                        ("审批角色", risk.approver_role),
                    ],
                )
            document.add_heading("人工审批记录", level=1)
            for approval in sorted(contract.approvals, key=lambda item: item.created_at):
                document.add_paragraph(
                    f"第 {approval.round_no} 轮 · "
                    f"{approval.reviewer.name if approval.reviewer else '—'} · "
                    f"{DECISION_LABELS.get(approval.decision, approval.decision)}：{approval.comment}"
                )
        elif comparison:
            document.add_heading("字段变化", level=1)
            self._docx_table(
                document,
                [
                    (item["label"], f"{item['from']} → {item['to']}")
                    for item in comparison.get("fields", [])
                ]
                or [("字段变化", "无字段变化")],
            )
            document.add_heading("风险变化", level=1)
            changes = []
            for item in comparison["risks"]["resolved"]:
                changes.append((item["title"], f"已解除 · {SEVERITY_LABELS.get(item['severity'], item['severity'])}"))
            for item in comparison["risks"]["added"]:
                changes.append((item["title"], f"新增 · {SEVERITY_LABELS.get(item['severity'], item['severity'])}"))
            for item in comparison["risks"]["changed"]:
                changes.append(
                    (
                        item["title"],
                        f"{item['from_status']} → {item['to_status']}；"
                        f"{item['from_severity']} → {item['to_severity']}",
                    )
                )
            self._docx_table(document, changes or [("风险变化", "无风险变化")])
            document.add_heading("条款变化", level=1)
            clause_lines = []
            for item in comparison["clauses"]["modified"]:
                clause_lines.append(f"修改：{item['title']}（第 {item.get('page', 1)} 页）")
            for item in comparison["clauses"]["added"]:
                clause_lines.append(f"新增：{item['title']}（第 {item.get('page', 1)} 页）")
            for item in comparison["clauses"]["removed"]:
                clause_lines.append(f"删除：{item['title']}（第 {item.get('page', 1)} 页）")
            for line in clause_lines or ["无条款结构变化"]:
                document.add_paragraph(line)
            document.add_heading("历次审批意见", level=1)
            for approval in sorted(contract.approvals, key=lambda item: item.created_at, reverse=True):
                document.add_paragraph(
                    f"{approval.created_at.strftime('%Y-%m-%d %H:%M')} · "
                    f"{approval.reviewer.name if approval.reviewer else '—'} · "
                    f"{DECISION_LABELS.get(approval.decision, approval.decision)}：{approval.comment}"
                )
        document.add_paragraph()
        footer = document.add_paragraph(
            "说明：本报告由合同审阅 Agent 辅助生成，仅用于内部审阅与审批记录，不构成法律意见。"
            "原始合同文件未被修改。"
        )
        footer.runs[0].font.size = Pt(8)
        document.save(path)

    def _docx_table(self, document, rows: list[tuple[str, str]]) -> None:
        table = document.add_table(rows=0, cols=2)
        table.style = "Table Grid"
        for label, value in rows:
            cells = table.add_row().cells
            cells[0].text = label
            cells[1].text = value
            for run in cells[0].paragraphs[0].runs:
                run.bold = True
        document.add_paragraph()
