from typing import Any

ASSESSMENT_REVISION = 9
LEGACY_ASSESSMENT_REVISIONS = (None, 7, 8)
SUPPORTED_ASSESSMENT_REVISIONS = (*LEGACY_ASSESSMENT_REVISIONS, ASSESSMENT_REVISION)

_LEGACY_CODES_IN_CURRENT_ORDER = (
    "DM-SY-01", "DM-SY-27", "DM-SY-40", "DM-SY-41",
    "DS-SY-02", "DS-SY-03", "DS-SY-04", "DS-SY-05", "DS-SY-06", "DS-SY-07", "DS-SY-36",
    "BI-SY-08", "BI-SY-09", "BI-SY-10", "BI-SY-11", "BI-SY-12", "BI-SY-13", "BI-SY-14", "BI-SY-29",
    "DP-SY-15", "DP-SY-28", "DP-SY-35", "DP-SY-38",
    "OE-SY-16", "OE-SY-17", "OE-SY-18", "OE-SY-19", "OE-SY-20", "OE-SY-21", "OE-SY-22",
    "OE-SY-30", "OE-SY-31", "OE-SY-37", "OE-SY-39",
    "OT-SY-23", "OT-SY-24", "OT-SY-25", "OT-SY-26", "OT-SY-32", "OT-SY-33", "OT-SY-34",
)

LEGACY_TO_CURRENT: dict[str, str] = {
    code: f"{code[:2]}-SY-{number:02}"
    for number, code in enumerate(_LEGACY_CODES_IN_CURRENT_ORDER, 1)
}
CURRENT_TO_LEGACY: dict[str, str] = {current: legacy for legacy, current in LEGACY_TO_CURRENT.items()}


def upgrade_criteria_codes(criteria: dict[str, Any], *, legacy: bool | None = None) -> dict[str, Any]:
    """Translate a legacy criteria document without editing its narrative or mutating the input."""
    if legacy is None:
        legacy = "DS-SY-02" in criteria.get("items", {})
    if not legacy:
        return criteria
    upgraded = dict(criteria)
    for key in ("items", "report_items"):
        if key in criteria:
            items = {LEGACY_TO_CURRENT.get(code, code): item for code, item in criteria[key].items()}
            if len(items) != len(criteria[key]):
                raise ValueError("기준 사본의 System Evidence 코드가 중복되었습니다.")
            upgraded[key] = dict(sorted(items.items(), key=lambda entry: (entry[0][-2:], entry[0])))
    if "report_groups" in criteria:
        upgraded["report_groups"] = {
            key: {**group, "codes": [LEGACY_TO_CURRENT.get(code, code) for code in group["codes"]]}
            for key, group in criteria["report_groups"].items()
        }
    return upgraded
