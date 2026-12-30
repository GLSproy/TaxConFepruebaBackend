-- 007_rls_tenant_isolation.sql
-- Aislamiento multi-tenant para acceso directo con JWT de usuario en Supabase.
-- El backend usa SupabaseRestClient con la API key de service_role, que bypassa RLS;
-- estas politicas protegen el acceso directo con anon/authenticated (PostgREST/JWT).
-- Las tablas publicas/catalogo (normative_documents, normative_chunks,
-- dataset_entrenamiento) no se tocan: siguen sin RLS segun 002_supabase_setup.sql.
-- Migracion idempotente.

-- Tenant actual del JWT de Supabase. En 001_initial_schema.sql tenant_id es VARCHAR(36).
-- Prioriza app_metadata.tenant_id y luego el claim superior tenant_id; si no hay claim, NULL.
CREATE OR REPLACE FUNCTION public.current_tenant_id()
RETURNS varchar
LANGUAGE sql
STABLE
AS $$
    SELECT COALESCE(
        NULLIF(auth.jwt() -> 'app_metadata' ->> 'tenant_id', ''),
        NULLIF(auth.jwt() ->> 'tenant_id', '')
    )::varchar;
$$;

COMMENT ON FUNCTION public.current_tenant_id() IS
    'Devuelve el tenant_id (varchar) del JWT de Supabase: app_metadata.tenant_id o claim tenant_id; NULL si no existe.';

REVOKE ALL ON FUNCTION public.current_tenant_id() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.current_tenant_id() TO authenticated, service_role;

GRANT USAGE ON SCHEMA public TO authenticated, service_role;

-- ============================================================================
-- Tablas privadas multi-tenant: tenant_id VARCHAR(36) (NOT NULL en 001 salvo audit_logs)
-- ============================================================================

-- companies
ALTER TABLE public.companies ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation ON public.companies;
CREATE POLICY tenant_isolation ON public.companies
    FOR ALL
    TO authenticated
    USING (tenant_id = public.current_tenant_id())
    WITH CHECK (tenant_id = public.current_tenant_id());
REVOKE ALL ON TABLE public.companies FROM anon;
GRANT SELECT, INSERT, UPDATE ON TABLE public.companies TO authenticated;
GRANT ALL ON TABLE public.companies TO service_role;

-- users
ALTER TABLE public.users ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation ON public.users;
CREATE POLICY tenant_isolation ON public.users
    FOR ALL
    TO authenticated
    USING (tenant_id = public.current_tenant_id())
    WITH CHECK (tenant_id = public.current_tenant_id());
REVOKE ALL ON TABLE public.users FROM anon;
GRANT SELECT, INSERT, UPDATE ON TABLE public.users TO authenticated;
GRANT ALL ON TABLE public.users TO service_role;

-- tax_periods
ALTER TABLE public.tax_periods ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation ON public.tax_periods;
CREATE POLICY tenant_isolation ON public.tax_periods
    FOR ALL
    TO authenticated
    USING (tenant_id = public.current_tenant_id())
    WITH CHECK (tenant_id = public.current_tenant_id());
REVOKE ALL ON TABLE public.tax_periods FROM anon;
GRANT SELECT, INSERT, UPDATE ON TABLE public.tax_periods TO authenticated;
GRANT ALL ON TABLE public.tax_periods TO service_role;

-- working_papers
ALTER TABLE public.working_papers ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation ON public.working_papers;
CREATE POLICY tenant_isolation ON public.working_papers
    FOR ALL
    TO authenticated
    USING (tenant_id = public.current_tenant_id())
    WITH CHECK (tenant_id = public.current_tenant_id());
REVOKE ALL ON TABLE public.working_papers FROM anon;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.working_papers TO authenticated;
GRANT ALL ON TABLE public.working_papers TO service_role;

-- alerts_log
ALTER TABLE public.alerts_log ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation ON public.alerts_log;
CREATE POLICY tenant_isolation ON public.alerts_log
    FOR ALL
    TO authenticated
    USING (tenant_id = public.current_tenant_id())
    WITH CHECK (tenant_id = public.current_tenant_id());
REVOKE ALL ON TABLE public.alerts_log FROM anon;
GRANT SELECT, INSERT, UPDATE ON TABLE public.alerts_log TO authenticated;
GRANT ALL ON TABLE public.alerts_log TO service_role;

-- audit_logs: tenant_id nullable en 001. La igualdad con current_tenant_id()
-- no acepta filas con tenant_id NULL ni escrituras sin tenant desde authenticated.
ALTER TABLE public.audit_logs ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation ON public.audit_logs;
CREATE POLICY tenant_isolation ON public.audit_logs
    FOR ALL
    TO authenticated
    USING (tenant_id = public.current_tenant_id())
    WITH CHECK (tenant_id = public.current_tenant_id());
REVOKE ALL ON TABLE public.audit_logs FROM anon;
GRANT SELECT, INSERT ON TABLE public.audit_logs TO authenticated;
GRANT ALL ON TABLE public.audit_logs TO service_role;

-- ============================================================================
-- tenants: solo lectura del propio tenant; sin escritura para authenticated
-- ============================================================================
ALTER TABLE public.tenants ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation ON public.tenants;
CREATE POLICY tenant_isolation ON public.tenants
    FOR SELECT
    TO authenticated
    USING (id = public.current_tenant_id());
REVOKE ALL ON TABLE public.tenants FROM anon;
REVOKE INSERT, UPDATE, DELETE ON TABLE public.tenants FROM authenticated;
GRANT SELECT ON TABLE public.tenants TO authenticated;
GRANT ALL ON TABLE public.tenants TO service_role;
