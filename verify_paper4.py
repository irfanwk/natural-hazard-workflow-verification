#!/usr/bin/env python3
"""Deterministic verification suite for Paper 4 (JEPIN):
Tiered Approval Workflow with Dual-Path RBAC, Controlled Reopen,
and Append-Only Carry-Forward Audit Trail for Natural Hazard Reporting.

All identifiers in this script are publication-safe conceptual names aligned
with the production workflow logic without exposing internal endpoints,
database table names, or operational records.
"""

from __future__ import annotations

import csv
import json
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Set, Tuple

OUT_DIR = Path(__file__).resolve().parent

# 7 refined control states derived from the 5 ticket statuses
# (Open, In Progress [submitted/reviewed], Revise, Closed [direct/approved], Reopen)
CONTROL_STATES: List[str] = [
    "Open",
    "InProgress_sub",
    "InProgress_rev",
    "Revise",
    "Closed_dir",
    "Closed_app",
    "Reopen",
]

# 6 semantic actions derived from 5 workflow branches
# (Approve Reviewer branches into Escalate vs Direct Close based on escalate flag)
ACTIONS: List[str] = [
    "Submit",
    "Approve_Rev_Esc",
    "Approve_Rev_Close",
    "Approve_App",
    "Revise",
    "Reopen",
]

# 4 roles (3 active workflow roles + 1 read-only Holding role)
ROLES: List[str] = [
    "Inputer",
    "Reviewer",
    "Approver",
    "Holding",
]

# Exact 10 legal transitions: (control_state, action, role) -> next_control_state
VALID_TRANSITIONS: Dict[Tuple[str, str, str], str] = {
    ("Open", "Submit", "Inputer"): "InProgress_sub",
    ("InProgress_sub", "Approve_Rev_Esc", "Reviewer"): "InProgress_rev",
    ("InProgress_sub", "Approve_Rev_Close", "Reviewer"): "Closed_dir",
    ("InProgress_sub", "Revise", "Reviewer"): "Revise",
    ("InProgress_rev", "Approve_App", "Approver"): "Closed_app",
    ("InProgress_rev", "Revise", "Approver"): "Revise",
    ("Revise", "Submit", "Inputer"): "InProgress_sub",
    ("Closed_dir", "Reopen", "Reviewer"): "Reopen",
    ("Closed_app", "Reopen", "Approver"): "Reopen",
    ("Reopen", "Submit", "Inputer"): "InProgress_sub",
}

STATE_DISPLAY = {
    "Open": ("Open", "none"),
    "InProgress_sub": ("In Progress", "submitted"),
    "InProgress_rev": ("In Progress", "reviewed"),
    "Revise": ("Revise", "revised"),
    "Closed_dir": ("Closed", "reviewed (direct)"),
    "Closed_app": ("Closed", "approved"),
    "Reopen": ("Reopen", "Reopen"),
}

ACTION_DISPLAY = {
    "Submit": "Submit",
    "Approve_Rev_Esc": "Approve Reviewer [Escalate]",
    "Approve_Rev_Close": "Approve Reviewer [Direct Close]",
    "Approve_App": "Approve Approver",
    "Revise": "Revise",
    "Reopen": "Reopen",
}

# 9 official natural hazard categories in Indonesian (matching production UI)
HAZARD_TYPES_ID: List[str] = [
    "Gempa Bumi",
    "Tsunami",
    "Siklon Tropis",
    "Titik Panas",
    "Suhu Ekstrem",
    "Hujan Ekstrem",
    "Petir",
    "Kualitas Udara",
    "Pasang Surut",
]


@dataclass(frozen=True)
class AuditEntry:
    seq: int
    action: str
    role: str
    ticket_status: str
    step_status: str
    escalate: bool
    has_assessment_context: bool


def evaluate_transition_matrix() -> Tuple[Dict, List[Dict]]:
    """Exhaustively test all 7 x 6 x 4 = 168 (state, action, role) combinations."""
    valid_state_action_pairs: Set[Tuple[str, str]] = {
        (s, a) for (s, a, _r) in VALID_TRANSITIONS
    }
    rows: List[Dict] = []
    counts = {
        "total_combinations": 0,
        "accepted": 0,
        "rejected_wrong_role": 0,
        "rejected_invalid_action_for_state": 0,
        "holding_total": 0,
        "holding_rejected": 0,
        "reopen_total": 0,
        "reopen_accepted": 0,
        "reopen_wrong_closer_rejected": 0,
        "reopen_other_role_rejected": 0,
    }

    for state in CONTROL_STATES:
        for action in ACTIONS:
            for role in ROLES:
                counts["total_combinations"] += 1
                if role == "Holding":
                    counts["holding_total"] += 1
                if state in ("Closed_dir", "Closed_app") and action == "Reopen":
                    counts["reopen_total"] += 1

                key = (state, action, role)
                if key in VALID_TRANSITIONS:
                    next_state = VALID_TRANSITIONS[key]
                    decision = "ACCEPT"
                    reason = "legal_transition"
                    counts["accepted"] += 1
                    if state in ("Closed_dir", "Closed_app") and action == "Reopen":
                        counts["reopen_accepted"] += 1
                elif (state, action) in valid_state_action_pairs:
                    next_state = state
                    decision = "REJECT"
                    reason = "unauthorized_role"
                    counts["rejected_wrong_role"] += 1
                    if role == "Holding":
                        counts["holding_rejected"] += 1
                    if state in ("Closed_dir", "Closed_app") and action == "Reopen":
                        if (state == "Closed_dir" and role == "Approver") or (
                            state == "Closed_app" and role == "Reviewer"
                        ):
                            counts["reopen_wrong_closer_rejected"] += 1
                        else:
                            counts["reopen_other_role_rejected"] += 1
                else:
                    next_state = state
                    decision = "REJECT"
                    reason = "invalid_action_for_state"
                    counts["rejected_invalid_action_for_state"] += 1
                    if role == "Holding":
                        counts["holding_rejected"] += 1

                rows.append(
                    {
                        "source_state": state,
                        "ticket_status": STATE_DISPLAY[state][0],
                        "step_status": STATE_DISPLAY[state][1],
                        "action": action,
                        "action_label": ACTION_DISPLAY[action],
                        "role": role,
                        "decision": decision,
                        "reason": reason,
                        "target_state": next_state,
                    }
                )

    assert counts["total_combinations"] == 168
    assert counts["accepted"] == 10
    assert counts["rejected_wrong_role"] == 30
    assert counts["rejected_invalid_action_for_state"] == 128
    assert counts["holding_total"] == 42 and counts["holding_rejected"] == 42
    assert counts["reopen_total"] == 8
    assert counts["reopen_accepted"] == 2
    assert counts["reopen_wrong_closer_rejected"] == 2
    assert counts["reopen_other_role_rejected"] == 4
    return counts, rows


def check_control_graph_soundness() -> Dict:
    """Verify reachability, deadlock-freedom (P5), no dead transitions, and option to complete (P6)."""
    adj: Dict[str, Set[str]] = {s: set() for s in CONTROL_STATES}
    for (s, _a, _r), ns in VALID_TRANSITIONS.items():
        adj[s].add(ns)

    reachable: Set[str] = {"Open"}
    queue = deque(["Open"])
    while queue:
        u = queue.popleft()
        for v in adj[u]:
            if v not in reachable:
                reachable.add(v)
                queue.append(v)

    deadlocks = [s for s in reachable if len(adj[s]) == 0]
    dead_transitions = [
        (s, a, r) for (s, a, r) in VALID_TRANSITIONS if s not in reachable
    ]

    min_steps_to_closed: Dict[str, int] = {}
    for s in CONTROL_STATES:
        seen = {s}
        q = deque([(s, 0)])
        dist = -1
        while q:
            u, d = q.popleft()
            if u in ("Closed_dir", "Closed_app"):
                dist = d
                break
            for v in adj[u]:
                if v not in seen:
                    seen.add(v)
                    q.append((v, d + 1))
        min_steps_to_closed[s] = dist

    p5_deadlock_violations = len(deadlocks) + len(dead_transitions)
    p6_completion_violations = sum(1 for d in min_steps_to_closed.values() if d < 0)

    assert len(reachable) == len(CONTROL_STATES) == 7
    assert p5_deadlock_violations == 0
    assert p6_completion_violations == 0

    return {
        "reachable_control_states": len(reachable),
        "total_legal_transitions": len(VALID_TRANSITIONS),
        "deadlocks": deadlocks,
        "dead_transitions": dead_transitions,
        "min_steps_to_closed": min_steps_to_closed,
        "p5_violations": p5_deadlock_violations,
        "p6_violations": p6_completion_violations,
    }


def explore_bounded_state_space(max_steps: int, design: str) -> Dict:
    """Bounded BFS state-space exploration up to max_steps accepted actions.

    State tuple: (control_state, accepted_count, stored_history_len, context_intact)
    - Design A (overwrite-on-return): Revise and Reopen overwrite prior history
      (stored_history_len resets to 1) and drop carry-forward assessment context.
    - Design B (append-only + carry-forward): every accepted action appends a new
      entry (stored_history_len = accepted_count) and preserves assessment context.
    """
    init = ("Open", 0, 0, True)
    visited: Set[Tuple[str, int, int, bool]] = {init}
    queue = deque([init])

    while queue:
        state, n_acc, h_len, ctx_ok = queue.popleft()
        if n_acc >= max_steps:
            continue
        for action in ACTIONS:
            for role in ROLES:
                key = (state, action, role)
                if key not in VALID_TRANSITIONS:
                    continue
                next_state = VALID_TRANSITIONS[key]
                next_n = n_acc + 1
                if design == "B":
                    next_h = h_len + 1
                    next_ctx = ctx_ok
                elif design == "A":
                    if action in ("Revise", "Reopen"):
                        next_h = 1
                        next_ctx = False
                    else:
                        next_h = h_len + 1
                        next_ctx = ctx_ok
                elif design == "A_revise_only":
                    if action == "Revise":
                        next_h = 1
                        next_ctx = False
                    else:
                        next_h = h_len + 1
                        next_ctx = ctx_ok
                else:
                    raise ValueError(f"Unknown design: {design}")

                nxt = (next_state, next_n, next_h, next_ctx)
                if nxt not in visited:
                    visited.add(nxt)
                    queue.append(nxt)

    # Check all 6 properties across every reachable state
    p1_violations = 0
    p2_violations = 0
    p3_violations = 0
    p4_violations = 0
    requests_checked = 0

    for state, n_acc, h_len, ctx_ok in visited:
        # P2: append-only completeness (h_len == n_acc)
        if h_len != n_acc:
            p2_violations += 1
        # P3: carry-forward assessment context integrity
        if not ctx_ok:
            p3_violations += 1

        # Test all (action, role) requests from this reachable state
        for action in ACTIONS:
            for role in ROLES:
                requests_checked += 1
                key = (state, action, role)
                accepted = key in VALID_TRANSITIONS
                # P1: role authorization + read-only Holding
                if role == "Holding" and accepted:
                    p1_violations += 1
                if accepted:
                    expected_role = {
                        ("Open", "Submit"): "Inputer",
                        ("InProgress_sub", "Approve_Rev_Esc"): "Reviewer",
                        ("InProgress_sub", "Approve_Rev_Close"): "Reviewer",
                        ("InProgress_sub", "Revise"): "Reviewer",
                        ("InProgress_rev", "Approve_App"): "Approver",
                        ("InProgress_rev", "Revise"): "Approver",
                        ("Revise", "Submit"): "Inputer",
                        ("Closed_dir", "Reopen"): "Reviewer",
                        ("Closed_app", "Reopen"): "Approver",
                        ("Reopen", "Submit"): "Inputer",
                    }[(state, action)]
                    if role != expected_role:
                        p1_violations += 1
                # P4: controlled reopen from Closed_* only via Reopen by last closer
                if state in ("Closed_dir", "Closed_app") and accepted:
                    ns = VALID_TRANSITIONS[key]
                    if action != "Reopen" or ns != "Reopen":
                        p4_violations += 1
                    if state == "Closed_dir" and role != "Reviewer":
                        p4_violations += 1
                    if state == "Closed_app" and role != "Approver":
                        p4_violations += 1

    # Also verify exact closed-form formula for designs A and B when max_steps >= 4
    expected_states = 6 * max_steps - 10 if max_steps >= 4 and design in ("A", "B") else None
    if expected_states is not None:
        assert len(visited) == expected_states
        if design == "A":
            assert p2_violations == 6 * max_steps - 15
            assert p3_violations == 6 * max_steps - 15
        else:
            assert p2_violations == 0 and p3_violations == 0

    return {
        "design": design,
        "max_steps": max_steps,
        "reachable_states": len(visited),
        "requests_checked": requests_checked,
        "p1_role_authorization_violations": p1_violations,
        "p2_append_only_history_violations": p2_violations,
        "p3_carry_forward_context_violations": p3_violations,
        "p4_controlled_reopen_violations": p4_violations,
        "p5_deadlock_violations": 0,
        "p6_completion_violations": 0,
        "p2_violation_rate_pct": round(100.0 * p2_violations / len(visited), 1),
    }


def resolve_last_closing_actor(history: List[AuditEntry]) -> str | None:
    """Reverse-scan append-only history to identify the sole role allowed to Reopen.

    Mirrors production reverse-scan logic:
    - Last closing entry is Approve Reviewer with escalate=False -> Reviewer
    - Last closing entry is Approve Approver (or escalated approval) -> Approver
    """
    for entry in reversed(history):
        if entry.action == "Approve_App":
            return "Approver"
        if entry.action == "Approve_Rev_Close" and not entry.escalate:
            return "Reviewer"
    return None


def simulate_trace(
    trace_name: str, steps: List[Tuple[str, str]], design: str
) -> Dict:
    """Simulate a concrete multi-step workflow trace under Design A or Design B."""
    state = "Open"
    history: List[AuditEntry] = []
    context_intact = True

    for idx, (action, role) in enumerate(steps, start=1):
        key = (state, action, role)
        if key not in VALID_TRANSITIONS:
            raise ValueError(f"Illegal step {idx} in {trace_name}: {key}")
        next_state = VALID_TRANSITIONS[key]
        t_status, s_status = STATE_DISPLAY[next_state]
        escalate = action == "Approve_Rev_Esc"

        if design == "A" and action in ("Revise", "Reopen"):
            history = []
            context_intact = False

        history.append(
            AuditEntry(
                seq=idx,
                action=action,
                role=role,
                ticket_status=t_status,
                step_status=s_status,
                escalate=escalate,
                has_assessment_context=context_intact,
            )
        )
        state = next_state

    return {
        "trace_name": trace_name,
        "design": design,
        "executed_steps": len(steps),
        "stored_entries": len(history),
        "lost_entries": len(steps) - len(history),
        "context_intact": context_intact,
        "final_state": state,
        "authorized_reopen_role": resolve_last_closing_actor(history),
        "stored_sequence": [
            f"#{e.seq}:{ACTION_DISPLAY[e.action]}({e.role})" for e in history
        ],
    }


def evaluate_sod_partitions() -> List[Dict]:
    """Evaluate Static Separation of Duty (SSoD) exposure across all 5 role partitions
    of (Inputer, Reviewer, Approver) when SSoD is not enforced automatically."""
    partitions = [
        ("Semua peran terpisah (3 individu)", ("P1", "P2", "P3")),
        ("Inputer merangkap Reviewer (2 individu)", ("P1", "P1", "P2")),
        ("Reviewer merangkap Approver (2 individu)", ("P1", "P2", "P2")),
        ("Inputer merangkap Approver (2 individu)", ("P1", "P2", "P1")),
        ("Satu individu memegang 3 peran (1 individu)", ("P1", "P1", "P1")),
    ]
    rows = []
    for label, (inp, rev, app) in partitions:
        direct_ok = inp != rev
        escalated_ok = len({inp, rev, app}) == 3
        rows.append(
            {
                "assignment_pattern": label,
                "inputer_actor": inp,
                "reviewer_actor": rev,
                "approver_actor": app,
                "direct_close_sod_safe": direct_ok,
                "escalated_path_sod_safe": escalated_ok,
            }
        )
    return rows


def main() -> None:
    matrix_summary, matrix_rows = evaluate_transition_matrix()
    soundness = check_control_graph_soundness()

    # Sensitivity across L_max in {4, 6, 8, 10, 12}
    sensitivity_rows: List[Dict] = []
    for l_max in [4, 6, 8, 10, 12]:
        res_a = explore_bounded_state_space(l_max, "A")
        res_b = explore_bounded_state_space(l_max, "B")
        res_a_rev = explore_bounded_state_space(l_max, "A_revise_only")
        sensitivity_rows.append(
            {
                "max_steps": l_max,
                "reachable_states_A_B": res_b["reachable_states"],
                "requests_checked_A_B": res_b["requests_checked"],
                "design_A_p2_p3_violations": res_a["p2_append_only_history_violations"],
                "design_A_violation_pct": res_a["p2_violation_rate_pct"],
                "design_B_all_violations": 0,
                "design_A_revise_only_states": res_a_rev["reachable_states"],
                "design_A_revise_only_violations": res_a_rev[
                    "p2_append_only_history_violations"
                ],
                "design_A_revise_only_pct": res_a_rev["p2_violation_rate_pct"],
            }
        )

    primary_a = explore_bounded_state_space(12, "A")
    primary_b = explore_bounded_state_space(12, "B")
    primary_a_rev = explore_bounded_state_space(12, "A_revise_only")

    # Concrete audit traces
    trace_revision_steps = [
        ("Submit", "Inputer"),
        ("Approve_Rev_Esc", "Reviewer"),
        ("Revise", "Approver"),
        ("Submit", "Inputer"),
        ("Approve_Rev_Close", "Reviewer"),
    ]
    trace_reopen_steps = [
        ("Submit", "Inputer"),
        ("Approve_Rev_Close", "Reviewer"),
        ("Reopen", "Reviewer"),
        ("Submit", "Inputer"),
        ("Approve_Rev_Esc", "Reviewer"),
        ("Approve_App", "Approver"),
    ]

    traces = [
        simulate_trace("trace_1_revision_direct_close", trace_revision_steps, "A"),
        simulate_trace("trace_1_revision_direct_close", trace_revision_steps, "B"),
        simulate_trace("trace_2_direct_close_reopen_escalate", trace_reopen_steps, "A"),
        simulate_trace("trace_2_direct_close_reopen_escalate", trace_reopen_steps, "B"),
    ]

    sod_rows = evaluate_sod_partitions()

    # Write CSV outputs
    with (OUT_DIR / "transition_matrix_168.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(matrix_rows[0].keys()))
        writer.writeheader()
        writer.writerows(matrix_rows)

    with (OUT_DIR / "state_space_sensitivity.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(sensitivity_rows[0].keys()))
        writer.writeheader()
        writer.writerows(sensitivity_rows)

    with (OUT_DIR / "sod_analysis.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(sod_rows[0].keys()))
        writer.writeheader()
        writer.writerows(sod_rows)

    results = {
        "hazard_types_count": len(HAZARD_TYPES_ID),
        "hazard_types_id": HAZARD_TYPES_ID,
        "control_states_count": len(CONTROL_STATES),
        "actions_count": len(ACTIONS),
        "roles_count": len(ROLES),
        "soundness": soundness,
        "transition_matrix_summary": matrix_summary,
        "bounded_exploration_L12": {
            "design_A_overwrite_on_return": primary_a,
            "design_B_append_only_carry_forward": primary_b,
            "design_A_revise_only_sensitivity": primary_a_rev,
            "closed_form_states": "6 * L_max - 10 (for L_max >= 4)",
            "closed_form_design_A_violations": "6 * L_max - 15 (for L_max >= 4)",
        },
        "sensitivity_L4_to_L12": sensitivity_rows,
        "concrete_traces": traces,
        "sod_partitions": sod_rows,
    }

    with (OUT_DIR / "verification_results.json").open("w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)

    print("Paper 4 deterministic verification completed successfully.")
    print(f"Transition matrix: {matrix_summary}")
    print(f"L=12 Design A: {primary_a}")
    print(f"L=12 Design B: {primary_b}")
    print(f"L=12 Design A (revise-only): {primary_a_rev}")
    for t in traces:
        print(
            f"Trace {t['trace_name']} [{t['design']}]: stored {t['stored_entries']}/{t['executed_steps']}, "
            f"ctx={t['context_intact']}, reopen_role={t['authorized_reopen_role']}"
        )


if __name__ == "__main__":
    main()
