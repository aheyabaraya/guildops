-- 012: let guildops_app call the two pgcrypto functions the auction functions use.
-- Scope: guildops_v07 app role only. pgcrypto lives in schema "extensions" on this project.
-- Forbidden target: aheyabaraya_prod.
grant usage on schema extensions to guildops_app;
grant execute on function extensions.gen_random_bytes(integer) to guildops_app;
grant execute on function extensions.digest(bytea, text) to guildops_app;
