"""Rule Engine — BOM/Routing 자동생성 (spec.md 5단계, dev-bom-quote-engine.md §2).

`RULE_TABLE` stands in for the DB-backed `rule_definition` table described in
the design doc. Conditions are a restricted DSL (comparisons/boolean logic
over a field whitelist only) evaluated through an AST allowlist -- no
arbitrary code execution, per §2.2's security requirement.
"""
import ast

FEATURE_FIELD_WHITELIST = {
    "material_code", "thickness_mm", "profile_type", "product_length_mm",
    "round_hole_count", "slot_hole_count", "hole_pitch_mm", "weld_length_mm",
    "tolerance_grade", "order_qty", "urgency_level",
}

_ALLOWED_NODES = (
    ast.Expression, ast.BoolOp, ast.And, ast.Or, ast.UnaryOp, ast.Not,
    ast.Compare, ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE,
    ast.Name, ast.Load, ast.Constant,
)


class UnsafeConditionError(Exception):
    pass


def evaluate_condition(expr: str, feature_vector: dict) -> bool:
    if expr == "True":
        return True
    tree = ast.parse(expr, mode="eval")
    for node in ast.walk(tree):
        if not isinstance(node, _ALLOWED_NODES):
            raise UnsafeConditionError(f"disallowed node {type(node).__name__} in condition: {expr}")
        if isinstance(node, ast.Name) and node.id not in FEATURE_FIELD_WHITELIST:
            raise UnsafeConditionError(f"field '{node.id}' not in whitelist: {expr}")
    code = compile(tree, "<rule_condition>", "eval")
    scope = {k: feature_vector.get(k) for k in FEATURE_FIELD_WHITELIST}
    return bool(eval(code, {"__builtins__": {}}, scope))


RULE_TABLE = [
    # --- MATERIAL_SELECT (exclusive) ---
    {"rule_id": "RULE-BOM-0001", "rule_group": "MATERIAL_SELECT", "priority": 10,
     "condition_expr": "material_code == 'STS304' and thickness_mm == 1.6",
     "action_type": "SELECT_MATERIAL",
     "action_payload": {"item_code": "MAT-STS304-1.6T", "description": "STS304 1.6T 코일", "unit": "kg"}},
    {"rule_id": "RULE-BOM-0002", "rule_group": "MATERIAL_SELECT", "priority": 10,
     "condition_expr": "material_code == 'STS304' and thickness_mm == 2.0",
     "action_type": "SELECT_MATERIAL",
     "action_payload": {"item_code": "MAT-STS304-2.0T", "description": "STS304 2.0T 코일", "unit": "kg"}},
    {"rule_id": "RULE-BOM-0003", "rule_group": "MATERIAL_SELECT", "priority": 10,
     "condition_expr": "material_code == 'SPCC' and thickness_mm == 1.2",
     "action_type": "SELECT_MATERIAL",
     "action_payload": {"item_code": "MAT-SPCC-1.2T", "description": "SPCC 1.2T 코일", "unit": "kg"}},
    {"rule_id": "RULE-BOM-0004", "rule_group": "MATERIAL_SELECT", "priority": 10,
     "condition_expr": "material_code == 'SGCC' and thickness_mm == 1.6",
     "action_type": "SELECT_MATERIAL",
     "action_payload": {"item_code": "MAT-SGCC-1.6T", "description": "SGCC 1.6T 코일", "unit": "kg"}},
    {"rule_id": "RULE-BOM-0005", "rule_group": "MATERIAL_SELECT", "priority": 90,
     "condition_expr": "True", "fallback": True,
     "action_type": "SELECT_MATERIAL",
     "action_payload": {"item_code": "MAT-GENERIC", "description": "미등록 재질/두께 조합 - 담당자 확인 필요", "unit": "kg"}},

    # --- PROCESS_ADD (cumulative) ---
    {"rule_id": "RULE-BOM-0010", "rule_group": "PROCESS_ADD", "priority": 20,
     "condition_expr": "round_hole_count > 0",
     "action_type": "ADD_PROCESS",
     "action_payload": {"process_code": "PROC-PUNCH-ROUND", "name": "원형 홀 타공", "qty_field": "round_hole_count"}},
    {"rule_id": "RULE-BOM-0011", "rule_group": "PROCESS_ADD", "priority": 20,
     "condition_expr": "slot_hole_count > 0",
     "action_type": "ADD_PROCESS",
     "action_payload": {"process_code": "PROC-PUNCH-SLOT", "name": "슬롯 타공", "qty_field": "slot_hole_count"}},
    {"rule_id": "RULE-BOM-0012", "rule_group": "PROCESS_ADD", "priority": 20,
     "condition_expr": "weld_length_mm > 0",
     "action_type": "ADD_PROCESS",
     "action_payload": {"process_code": "PROC-WELD-HF", "name": "고주파 용접", "qty_field": "weld_length_mm"}},
    {"rule_id": "RULE-BOM-0013", "rule_group": "PROCESS_ADD", "priority": 5,
     "condition_expr": "True",
     "action_type": "ADD_PROCESS",
     "action_payload": {"process_code": "PROC-CUT", "name": "절단", "qty_field": "product_length_mm"}},
    {"rule_id": "RULE-BOM-0014", "rule_group": "PROCESS_ADD", "priority": 5,
     "condition_expr": "True",
     "action_type": "ADD_PROCESS",
     "action_payload": {"process_code": "PROC-INSPECT", "name": "검사", "qty_field": None}},

    # --- ROUTING_SELECT (exclusive) ---
    {"rule_id": "RULE-BOM-0020", "rule_group": "ROUTING_SELECT", "priority": 10,
     "condition_expr": "profile_type == 'C_CHANNEL'",
     "action_type": "SET_ROUTING",
     "action_payload": {"routing_code": "ROUTE-C-FORM", "name": "C형 롤포밍 Routing",
                         "steps": ["절단", "타공", "롤포밍", "용접(해당시)", "검사", "포장"]}},
    {"rule_id": "RULE-BOM-0021", "rule_group": "ROUTING_SELECT", "priority": 90,
     "condition_expr": "True", "fallback": True,
     "action_type": "SET_ROUTING",
     "action_payload": {"routing_code": "ROUTE-GENERIC", "name": "표준 Routing 미매칭 - 수작업 확인",
                         "steps": ["절단", "검사"]}},
]

CORE_PROCESSES_REQUIRED = {"절단", "검사"}


def _matches(rule, feature_vector):
    return evaluate_condition(rule["condition_expr"], feature_vector)


def generate_bom(feature_vector: dict) -> dict:
    execution_log = []
    bom_items = []
    matched_rule_ids = []
    group_confidences = {}
    coverage_gap = False
    conflict_detected = False

    exclusive_groups = ["MATERIAL_SELECT", "ROUTING_SELECT"]
    results_by_group = {}

    for group in exclusive_groups:
        candidates = [r for r in RULE_TABLE if r["rule_group"] == group and _matches(r, feature_vector)]
        non_fallback = [r for r in candidates if not r.get("fallback")]
        matched_rule_ids.extend(r["rule_id"] for r in candidates)

        if non_fallback:
            non_fallback.sort(key=lambda r: r["priority"])
            if len(non_fallback) > 1 and non_fallback[0]["priority"] == non_fallback[1]["priority"]:
                conflict_detected = True
            applied = non_fallback[0]
            group_confidences[group] = 1.0
        else:
            fallback = next((r for r in candidates if r.get("fallback")), None)
            if fallback:
                applied = fallback
                group_confidences[group] = 0.7
                coverage_gap = True
            else:
                applied = None
                group_confidences[group] = 0.0
                coverage_gap = True

        results_by_group[group] = applied
        execution_log.append({
            "rule_group": group,
            "matched_rule_ids": [r["rule_id"] for r in candidates],
            "applied_rule_id": applied["rule_id"] if applied else None,
            "conflict_detected": conflict_detected,
        })
        if applied:
            bom_items.append({
                "rule_group": group,
                "rule_id": applied["rule_id"],
                "action_type": applied["action_type"],
                "payload": applied["action_payload"],
            })

    processes = []
    process_candidates = [r for r in RULE_TABLE if r["rule_group"] == "PROCESS_ADD" and _matches(r, feature_vector)]
    matched_rule_ids.extend(r["rule_id"] for r in process_candidates)
    for r in process_candidates:
        payload = dict(r["action_payload"])
        qty_field = payload.pop("qty_field", None)
        qty = feature_vector.get(qty_field) if qty_field else None
        processes.append({"rule_id": r["rule_id"], **payload, "qty": qty})
    execution_log.append({
        "rule_group": "PROCESS_ADD",
        "matched_rule_ids": [r["rule_id"] for r in process_candidates],
        "applied_rule_id": "ALL (cumulative)",
        "conflict_detected": False,
    })

    routing = results_by_group.get("ROUTING_SELECT")
    routing_payload = routing["action_payload"] if routing else {"routing_code": None, "name": None, "steps": []}
    core_process_missing = not CORE_PROCESSES_REQUIRED.issubset(set(routing_payload.get("steps", [])))

    if group_confidences:
        rule_confidence = min(group_confidences.values())
    else:
        rule_confidence = 0.0
    if core_process_missing:
        rule_confidence = 0.0

    return {
        "drawing_id": feature_vector["drawing_id"],
        "material_selection": next((i for i in bom_items if i["rule_group"] == "MATERIAL_SELECT"), None),
        "processes": processes,
        "routing": routing_payload,
        "bom_items": bom_items,
        "matched_rule_ids": sorted(set(matched_rule_ids)),
        "rule_execution_log": execution_log,
        "conflict_detected": conflict_detected,
        "coverage_gap": coverage_gap,
        "core_process_missing": core_process_missing,
        "rule_confidence": round(rule_confidence, 3),
    }
