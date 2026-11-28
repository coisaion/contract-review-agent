from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "evaluation" / "pilot-redacted-200.json"


NDA_RISK = """
保密协议
甲方：{party_a}
乙方：{party_b}
第一条 保密信息
保密信息指一方以书面、口头或电子方式向另一方披露的一切商业、技术和经营信息。
第二条 保密期限
本协议项下保密期限为十年。
第三条 单方义务
仅乙方承担保密义务，未经甲方同意不得披露。
第四条 争议解决
因本协议产生的争议由双方协商解决。
"""

NDA_CLEAN = """
双向保密协议
甲方：{party_a}
乙方：{party_b}
第一条 保密信息
保密信息指一方在本项目合作中向另一方披露并明确标注为保密的信息，包括技术资料、报价和经营数据。
第二条 保密期限
保密期限为三年，自本协议生效之日起算。
第三条 例外与返还
已进入公众领域、一方已合法持有或独立开发的信息不属于保密信息。合作终止后，接收方应按披露方要求返还或销毁保密资料。
第四条 人员与救济
接收方可向确有必要的员工和顾问披露保密信息，但应施加同等保密义务。违反保密义务的，应承担损失赔偿，披露方有权申请禁令。
第五条 适用法律
本协议适用中华人民共和国法律。
生效日期：2026年1月1日；有效期至2028年12月31日。
"""

PROC_RISK = """
采购合同
甲方：{party_a}
乙方：{party_b}
第一条 合同价款
合同金额：人民币120,000元。
第二条 付款
甲方应在收到发票后90日内支付货款。
第三条 期限
本合同有效期一年。期限届满前90日，任何一方未书面通知不续约的，本合同自动续期一年。
第四条 责任
供应商对其交付产品承担无限责任。
第五条 争议解决
双方应友好协商解决争议。
"""

PROC_CLEAN = """
采购合同
甲方：{party_a}
乙方：{party_b}
第一条 合同价款
合同金额：人民币380,000元。
第二条 付款
甲方在验收合格后30日内支付货款。
第三条 验收标准
验收标准、验收期限和验收方式见附件，验收合格是付款前提。
第四条 质保与售后
乙方提供两年质保和售后维修响应服务。
第五条 责任与知识产权
乙方累计赔偿责任不超过合同总金额。乙方保证采购标的及软件许可不侵犯知识产权。
第六条 数据与保密
乙方应遵守数据安全要求，对甲方资料承担保密义务。
第七条 终止
一方重大违约时，另一方有权解除合同；甲方可提前30日书面通知终止合同。
第八条 适用法律
本合同适用中华人民共和国法律，争议提交上海仲裁委员会仲裁。
"""

SERVICE_RISK = """
技术服务合同
甲方：{party_a}
乙方：{party_b}
第一条 服务范围
乙方提供系统运维服务。
第二条 付款
甲方应在收到发票后90日内支付服务费。
第三条 责任
乙方承担无限责任。
第四条 争议解决
双方应友好协商解决争议。
"""

SERVICE_CLEAN = """
技术服务合同
甲方：{party_a}
乙方：{party_b}
第一条 服务范围
乙方提供系统运维服务，服务水平应达到99.9%可用性，故障响应时间为30分钟。
第二条 付款
甲方在验收后30日内支付服务费。
第三条 责任
乙方累计赔偿责任不超过合同总金额。
第四条 数据与知识产权
乙方应遵守数据安全要求，定制成果的知识产权归甲方所有。
第五条 分包与保密
未经甲方书面同意，乙方不得分包。乙方应履行保密义务，合同终止后返还或删除甲方资料。
第六条 终止
甲方可提前30日书面通知解除合同。
第七条 适用法律
本合同适用中华人民共和国法律。
"""

RISK_CODES = {
    "NDA": ["NDA-TERM", "NDA-RETURN", "NDA-EXCEPTIONS", "NDA-MUTUAL", "NDA-REP", "NDA-LAW", "NDA-REMEDY"],
    "PROCUREMENT": [
        "PROC-LIABILITY",
        "PROC-PAYMENT",
        "PROC-ACCEPTANCE",
        "PROC-AUTO-RENEWAL",
        "PROC-TERMINATION",
        "PROC-WARRANTY",
        "PROC-LAW",
        "PROC-DATA",
        "PROC-IP",
    ],
    "SERVICE": [
        "SERVICE-LIABILITY",
        "SERVICE-PAYMENT",
        "SERVICE-SLA",
        "SERVICE-TERMINATION",
        "SERVICE-DATA",
        "SERVICE-IP",
        "SERVICE-LAW",
        "SERVICE-SUBCONTRACT",
        "SERVICE-CONF",
    ],
}
TEMPLATES = {
    "NDA": (NDA_RISK, NDA_CLEAN),
    "PROCUREMENT": (PROC_RISK, PROC_CLEAN),
    "SERVICE": (SERVICE_RISK, SERVICE_CLEAN),
}


def build_cases() -> list[dict]:
    cases: list[dict] = []
    for contract_type, (risky, clean) in TEMPLATES.items():
        for index in range(1, 68):
            is_risky = index % 2 == 1
            template = risky if is_risky else clean
            party_a = f"启明样例科技{index:02d}有限公司"
            party_b = f"远山脱敏服务{index:02d}有限公司"
            cases.append(
                {
                    "id": f"{contract_type.lower()}-redacted-{index:02d}",
                    "title": f"{contract_type}-脱敏样例-{index:02d}",
                    "contract_type_hint": contract_type,
                    "text": template.format(party_a=party_a, party_b=party_b).strip(),
                    "expected": {
                        "contract_type": contract_type,
                        "fields": {
                            "contract_type": {
                                "NDA": "保密协议",
                                "PROCUREMENT": "采购合同",
                                "SERVICE": "服务合同",
                            }[contract_type]
                        },
                        "risk_codes": RISK_CODES[contract_type] if is_risky else [],
                    },
                }
            )
    return cases


def main() -> None:
    payload = {
        "name": "contract-review-pilot-redacted-200",
        "description": (
            "201 anonymized evaluation cases for NDA, procurement and service contracts. "
            "Organizations and identifiers are synthetic; no client data is included."
        ),
        "cases": build_cases(),
    }
    OUTPUT.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Generated {len(payload['cases'])} cases at {OUTPUT}")


if __name__ == "__main__":
    main()
