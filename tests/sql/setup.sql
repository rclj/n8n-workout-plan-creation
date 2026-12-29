-- What Supabase already has and a plain Postgres does not.
create schema extensions;
create role anon;
create role authenticated;
create role service_role bypassrls;
grant usage on schema public, extensions to anon, authenticated, service_role;
