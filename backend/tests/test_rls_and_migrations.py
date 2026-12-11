"""Database migration, Row Level Security (RLS), and RBAC matrix tests (Phase 9)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from support import InMemorySupabaseGateway, make_supabase_jwt

MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "supabase" / "migrations"


def _all_sql() -> str:
    files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    assert len(files) >= 7, f"Expected migrations 0001..0007, found {[f.name for f in files]}"
    return "\n".join(f.read_text(encoding="utf-8") for f in files)


def test_every_domain_table_has_rls_enabled() -> None:
    sql = _all_sql().lower()
    expected_tables = [
        "public.profiles",
        "public.airports",
        "public.runways",
        "public.inspections",
        "public.inspection_images",
        "public.defects",
        "public.inspection_comparisons",
        "public.reports",
        "public.severity_criteria",
    ]
    for table in expected_tables:
        assert f"alter table {table} enable row level security;" in sql, f"Missing RLS enable for {table}"


def test_private_buckets_and_safety_constraints_present() -> None:
    sql = _all_sql().lower()
    for bucket in ("inspection-originals", "inspection-annotated", "inspection-reports"):
        assert f"'{bucket}'" in sql
    assert "public = excluded.public" in sql

    # Non-negotiable DB CHECK constraints & privilege escalation guards
    required_snippets = [
        "defects_demo_has_no_confidence",
        "defects_demo_source_consistent",
        "defects_manual_has_no_model_output",
        "defects_manual_is_confirmed",
        "defects_severity_has_source",
        "defects_severity_override_complete",
        "defects_false_positive_unassessed",
        "defects_verified_needs_assessment",
        "severity_criteria_approval_complete",
        "chk_distinct_inspections",
        "uq_comparison_pair",
        "role = public.current_user_role()",
        "requested_role not in ('inspector', 'researcher', 'viewer')",
    ]
    for snippet in required_snippets:
        assert snippet in sql, f"Missing expected SQL constraint/guard: {snippet}"


@pytest.mark.parametrize(
    ("role", "can_create"),
    [
        ("admin", True),
        ("inspector", True),
        ("researcher", True),
        ("viewer", False),
        ("unknown_role", False),
    ],
)
def test_rbac_writer_allowlist_across_roles(
    client: TestClient,
    fake_gateway: InMemorySupabaseGateway,
    role: str,
    can_create: bool,
) -> None:
    uid = f"role-{role}"
    fake_gateway.profiles[uid] = {
        "id": uid,
        "email": f"{uid}@runwayai.test",
        "full_name": f"User {role}",
        "role": role,
    }
    headers = {"Authorization": f"Bearer {make_supabase_jwt(uid, role=role)}"}

    resp = client.post(
        "/api/v1/airports",
        headers=headers,
        json={"airport_name": f"RBAC Field {role}", "airport_code": "KRBC"},
    )
    assert resp.status_code == (201 if can_create else 403)
