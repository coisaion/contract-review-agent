from __future__ import annotations

from io import BytesIO

from docx import Document as DocxDocument
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.contract_service import ContractService
from app.auth.passwords import hash_password
from app.config import Settings
from app.constants import ROLE_ADMIN
from app.models import ApprovalTemplate, Contract, Rule, User
from app.rules.defaults import DEFAULT_RULES


USERS = [
    {
        "id": "user-submitter",
        "name": "林知夏",
        "email": "submitter@example.local",
        "password": "Demo123!",
        "role": "submitter",
        "title": "业务提交人",
        "initials": "林",
        "color": "#2c5d8f",
    },
    {
        "id": "user-legal",
        "name": "周砚",
        "email": "legal@example.local",
        "password": "Demo123!",
        "role": "legal",
        "title": "法务审阅人",
        "initials": "周",
        "color": "#0f5e56",
    },
    {
        "id": "user-admin",
        "name": "陈衡",
        "email": "admin@example.local",
        "password": "Demo123!",
        "role": "admin",
        "title": "合同管理员",
        "initials": "陈",
        "color": "#c14e33",
    },
    {
        "id": "user-legal-lead",
        "name": "沈律",
        "email": "lead@example.local",
        "password": "Demo123!",
        "role": "legal_lead",
        "title": "法务主管",
        "initials": "沈",
        "color": "#7b5b2d",
    },
    {
        "id": "user-finance",
        "name": "许宁",
        "email": "finance@example.local",
        "password": "Demo123!",
        "role": "finance",
        "title": "财务审批人",
        "initials": "许",
        "color": "#49627d",
    },
]


def seed_reference_data(
    db: Session,
    *,
    include_demo_users: bool = True,
) -> None:
    if include_demo_users:
        for item in USERS:
            if db.get(User, item["id"]) is not None:
                continue
            values = {key: value for key, value in item.items() if key != "password"}
            db.add(
                User(
                    **values,
                    password_hash=hash_password(item["password"]),
                    is_active=True,
                )
            )

    existing_codes = set(db.scalars(select(Rule.code)))
    for index, item in enumerate(DEFAULT_RULES):
        if item["code"] in existing_codes:
            continue
        db.add(
            Rule(
                id=f"rule_{item['code'].lower().replace('-', '_')}",
                code=item["code"],
                contract_type=item["contract_type"],
                name=item["name"],
                category=item["category"],
                severity=item["severity"],
                description=item["description"],
                suggestion=item["suggestion"],
                approver_role=item["approver_role"],
                active=True,
                config=item["config"],
                sort_order=item["sort_order"] or index,
            )
        )
    db.flush()
    admin = db.get(User, "user-admin")
    if admin is None:
        admin = db.scalar(
            select(User)
            .where(User.role == ROLE_ADMIN, User.is_active.is_(True))
            .order_by(User.created_at)
            .limit(1)
        )
    if admin is not None:
        seed_approval_templates(db, created_by=admin)
    db.commit()


def seed_approval_templates(db: Session, *, created_by: User) -> None:
    templates = [
        {
            "id": "tpl_nda_high_risk",
            "name": "NDA 高风险审批",
            "contract_type": "NDA",
            "priority": 10,
            "conditions": {"risk_levels": ["HIGH"]},
            "steps": [{"role": "legal"}, {"role": "legal_lead"}],
        },
        {
            "id": "tpl_nda_standard",
            "name": "NDA 标准审批",
            "contract_type": "NDA",
            "priority": 100,
            "conditions": {},
            "steps": [{"role": "legal"}],
        },
        {
            "id": "tpl_proc_high_amount",
            "name": "采购合同高金额审批",
            "contract_type": "PROCUREMENT",
            "priority": 10,
            "conditions": {"amount_gte": 500000},
            "steps": [{"role": "legal"}, {"role": "finance"}, {"role": "legal_lead"}],
        },
        {
            "id": "tpl_proc_high_risk",
            "name": "采购合同高风险审批",
            "contract_type": "PROCUREMENT",
            "priority": 20,
            "conditions": {"risk_levels": ["HIGH"]},
            "steps": [{"role": "legal"}, {"role": "legal_lead"}],
        },
        {
            "id": "tpl_proc_standard",
            "name": "采购合同标准审批",
            "contract_type": "PROCUREMENT",
            "priority": 100,
            "conditions": {},
            "steps": [{"role": "legal"}],
        },
        {
            "id": "tpl_service_high_amount",
            "name": "服务合同高金额审批",
            "contract_type": "SERVICE",
            "priority": 10,
            "conditions": {"amount_gte": 500000},
            "steps": [{"role": "legal"}, {"role": "finance"}, {"role": "legal_lead"}],
        },
        {
            "id": "tpl_service_high_risk",
            "name": "服务合同高风险审批",
            "contract_type": "SERVICE",
            "priority": 20,
            "conditions": {"risk_levels": ["HIGH"]},
            "steps": [{"role": "legal"}, {"role": "legal_lead"}],
        },
        {
            "id": "tpl_service_standard",
            "name": "服务合同标准审批",
            "contract_type": "SERVICE",
            "priority": 100,
            "conditions": {},
            "steps": [{"role": "legal"}],
        },
    ]
    for item in templates:
        if db.get(ApprovalTemplate, item["id"]) is None:
            db.add(
                ApprovalTemplate(
                    **item,
                    active=True,
                    created_by=created_by.id,
                )
            )


def _docx_bytes(text: str) -> bytes:
    document = DocxDocument()
    for line in text.strip().splitlines():
        document.add_paragraph(line)
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


NDA_V1 = """
保密协议
甲方：上海启明科技有限公司
乙方：北京远山数据有限公司
鉴于双方拟就企业数据治理项目开展合作，双方同意就保密事项作出约定。
第一条 保密信息
保密信息指一方以书面、口头、电子或其他方式向另一方披露的一切商业、技术、财务和经营信息。
第二条 保密期限
本协议项下保密义务的保密期限为八年。
第三条 保密义务
仅乙方承担本协议项下的保密义务，未经甲方书面同意，不得向任何第三方披露。
第四条 违约后果
乙方违反保密义务的，甲方有权要求乙方赔偿全部损失。
第五条 争议解决
因本协议产生的争议，双方应友好协商；协商不成的，提交甲方所在地有管辖权的法院处理。
""".strip()

NDA_V2 = """
双向保密协议
甲方：上海启明科技有限公司
乙方：北京远山数据有限公司
第一条 保密信息
保密信息指一方在本项目合作中向另一方披露并明确标注为保密的信息，包括技术资料、报价、系统架构和经营数据。
第二条 保密期限
保密期限为三年，自本协议生效之日起算。
第三条 例外与返还
已进入公众领域、接收方已合法持有或独立开发的信息不属于保密信息。合作终止后，接收方应按披露方要求返还或销毁保密资料。
第四条 人员与救济
接收方可向确有知悉必要的员工、顾问和关联方披露保密信息，但应施加同等保密义务。违反保密义务的，应承担损失赔偿，披露方有权申请禁令或临时措施。
第五条 适用法律
本协议适用中华人民共和国法律。
生效日期：2026年1月1日；有效期至2028年12月31日。
""".strip()

PROCUREMENT_TEXT = """
采购合同
甲方：上海启明科技有限公司
乙方：江南精密制造有限公司
第一条 合同标的
乙方向甲方供应精密传感器组件，合同金额：人民币1,280,000元。
第二条 付款
甲方应在收到发票后90日内支付货款，乙方应先完成全部交付。
第三条 合同期限
本合同有效期一年。期限届满前60日，任何一方未书面通知不续约的，本合同自动续期一年。
第四条 责任
供应商对其交付产品承担无限责任，并应赔偿甲方因此遭受的全部损失。
第五条 售后服务
乙方提供一年质保，并在收到通知后48小时内响应。
第六条 争议解决
因本合同产生的争议，双方应友好协商；协商不成的，提交甲方所在地法院处理。
""".strip()

SERVICE_TEXT = """
技术服务合同
甲方：上海启明科技有限公司
乙方：北京远山数据有限公司
第一条 服务范围
乙方提供企业数据平台运维服务，服务水平应达到99.9%可用性，一级故障响应时间为30分钟。
第二条 服务费与付款
合同总金额为人民币480,000元，甲方在验收后30日内支付服务费。
第三条 责任上限
乙方累计赔偿责任不超过合同总金额，但保密违约和故意、重大过失不受该上限限制。
第四条 数据与知识产权
乙方应遵守数据安全和个人信息保护要求，定制成果的知识产权归甲方所有。
第五条 分包与保密
未经甲方书面同意，乙方不得分包。乙方应履行保密义务，合同终止后返还或删除甲方资料。
第六条 终止
甲方可提前30日书面通知解除合同，乙方应提供不少于15日的过渡协助。
第七条 适用法律
本合同适用中华人民共和国法律。
""".strip()


def _ingest_contract(
    service: ContractService,
    *,
    actor: User,
    text: str,
    filename: str,
    title: str,
    contract_type_hint: str,
) -> Contract:
    contract, job = service.create_upload(
        actor=actor,
        content=_docx_bytes(text),
        filename=filename,
        mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        title=title,
        contract_type_hint=contract_type_hint,
    )
    service.process_job(job.id)
    return service.get_contract(contract.id)


def _ingest_revision(
    service: ContractService,
    *,
    actor: User,
    contract_id: str,
    text: str,
    filename: str,
    contract_type_hint: str,
) -> Contract:
    contract, job = service.create_version_upload(
        contract_id=contract_id,
        actor=actor,
        content=_docx_bytes(text),
        filename=filename,
        mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        title=None,
        contract_type_hint=contract_type_hint,
    )
    service.process_job(job.id)
    return service.get_contract(contract.id)


def seed_demo_contracts(db: Session, settings: Settings) -> None:
    if db.scalar(select(Contract.id).limit(1)) is not None:
        return
    submitter = db.get(User, "user-submitter")
    legal = db.get(User, "user-legal")
    if submitter is None or legal is None:
        return

    service = ContractService(db, settings)
    nda = _ingest_contract(
        service,
        actor=submitter,
        text=NDA_V1,
        filename="企业数据治理项目保密协议-v1.docx",
        title="企业数据治理项目保密协议",
        contract_type_hint="NDA",
    )
    nda = _ingest_revision(
        service,
        actor=submitter,
        contract_id=nda.id,
        text=NDA_V2,
        filename="企业数据治理项目保密协议-v2.docx",
        contract_type_hint="NDA",
    )
    nda = service.submit_for_review(
        nda.id,
        submitter,
        "第二轮修订已补充双向义务、保密例外和资料返还机制，请审阅。",
    )
    service.decide(
        nda.id,
        legal,
        "RETURNED",
        "责任上限条款仍未明确，且保密期限的起算方式需要补充。请修订后重新提交。",
    )

    procurement = _ingest_contract(
        service,
        actor=submitter,
        text=PROCUREMENT_TEXT,
        filename="精密传感器组件采购合同.docx",
        title="精密传感器组件采购合同",
        contract_type_hint="PROCUREMENT",
    )
    service.submit_for_review(
        procurement.id,
        submitter,
        "供应商已确认交付计划，请法务优先审阅责任与续约条款。",
    )

    service_contract = _ingest_contract(
        service,
        actor=submitter,
        text=SERVICE_TEXT,
        filename="企业数据平台运维服务合同.docx",
        title="企业数据平台运维服务合同",
        contract_type_hint="SERVICE",
    )
    service_contract = service.submit_for_review(
        service_contract.id,
        submitter,
        "年度运维服务续签，服务指标和数据保护条款已完成确认。",
    )
    service.decide(
        service_contract.id,
        legal,
        "APPROVED",
        "核心条款与标准模板一致，同意签署。",
    )
