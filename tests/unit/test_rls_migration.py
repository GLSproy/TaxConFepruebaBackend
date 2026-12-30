from pathlib import Path

MIGRATION_PATH = (
    Path(__file__).resolve().parents[2]
    / "backend"
    / "db"
    / "migrations"
    / "007_rls_tenant_isolation.sql"
)

PRIVATE_TABLES = (
    "companies",
    "users",
    "tax_periods",
    "working_papers",
    "alerts_log",
    "audit_logs",
)

PUBLIC_TABLES = (
    "normative_documents",
    "normative_chunks",
    "dataset_entrenamiento",
)


def _sql() -> str:
    assert MIGRATION_PATH.exists(), f"No existe la migracion {MIGRATION_PATH}"
    return MIGRATION_PATH.read_text(encoding="utf-8")


def test_migration_exists_and_is_idempotent() -> None:
    sql = _sql()
    assert "CREATE OR REPLACE FUNCTION public.current_tenant_id()" in sql
    assert "DROP POLICY IF EXISTS tenant_isolation" in sql
    assert sql.count("DROP POLICY IF EXISTS tenant_isolation") >= len(PRIVATE_TABLES) + 1
    assert "ENABLE ROW LEVEL SECURITY" in sql


def test_current_tenant_id_reads_supabase_jwt_claim() -> None:
    sql = _sql()
    assert "auth.jwt()" in sql
    assert "'app_metadata'" in sql
    assert "- >> 'tenant_id'" not in sql
    assert "'tenant_id'" in sql
    assert "RETURNS varchar" in sql
    assert "NULLIF" in sql


def test_rls_enabled_and_policy_created_for_private_tables() -> None:
    sql = _sql()
    for table in PRIVATE_TABLES:
        assert f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY;" in sql, table
        assert f"CREATE POLICY tenant_isolation ON public.{table}" in sql, table
        assert f"ON public.{table}\n    FOR ALL\n    TO authenticated" in sql, table
    assert sql.count("USING (tenant_id = public.current_tenant_id())") >= len(PRIVATE_TABLES)
    assert sql.count("WITH CHECK (tenant_id = public.current_tenant_id())") >= len(PRIVATE_TABLES)


def test_public_tables_do_not_enable_rls() -> None:
    sql = _sql()
    for table in PUBLIC_TABLES:
        assert f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY" not in sql, table


def test_tenants_only_self_select_policy() -> None:
    sql = _sql()
    assert "ALTER TABLE public.tenants ENABLE ROW LEVEL SECURITY;" in sql
    tenants_block = sql.split("ALTER TABLE public.tenants ENABLE ROW LEVEL SECURITY;", 1)[1]
    assert "CREATE POLICY tenant_isolation ON public.tenants" in tenants_block
    assert "FOR SELECT" in tenants_block
    assert "TO authenticated" in tenants_block
    assert "USING (id = public.current_tenant_id())" in tenants_block
    assert "GRANT SELECT ON TABLE public.tenants TO authenticated;" in sql
    assert "REVOKE INSERT, UPDATE, DELETE ON TABLE public.tenants FROM authenticated;" in sql


def test_privileges_revoke_anon_and_grant_minimum_to_authenticated() -> None:
    sql = _sql()
    lines = [line.strip() for line in sql.splitlines()]
    for table in PRIVATE_TABLES + ("tenants",):
        assert f"REVOKE ALL ON TABLE public.{table} FROM anon;" in sql, table
    for table in PRIVATE_TABLES:
        grants = [
            line
            for line in lines
            if line.startswith("GRANT ") and f"ON TABLE public.{table} TO authenticated;" in line
        ]
        assert len(grants) == 1, table
        assert f"GRANT ALL ON TABLE public.{table} TO service_role;" in sql, table
    assert "GRANT SELECT, INSERT ON TABLE public.audit_logs TO authenticated;" in sql
    assert "GRANT SELECT ON TABLE public.tenants TO authenticated;" in sql
    assert "service_role" in sql and "bypassa RLS" in sql
