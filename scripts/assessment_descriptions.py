"""레거시 평가 모델의 System Evidence 기준 설명."""

from easm_agent.models import load_criteria

_CRITERIA = load_criteria()
ITEM_DETAILS = {
    code: "\n".join((item["evidence"], f'{item["numerator"]} / {item["denominator"]}', item["limit"]))
    for code, item in _CRITERIA["items"].items()
    if code not in _CRITERIA["report_items"]
}
