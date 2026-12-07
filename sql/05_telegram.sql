-- 05_telegram.sql · Agente Perry · Mejora 2: el bot de Telegram conversa con cada empresa.
-- Pegar entero en el SQL Editor de Supabase y pulsar Run.
--
-- Cómo se vincula un chat de Telegram con una cuenta de la web:
--   1. En la web, con sesión, "Conectar con Telegram" crea un código de un solo uso (telegram_codigos).
--   2. La empresa escribe /vincular <código> a mi bot.
--   3. La función bot-telegram comprueba el código y guarda chat_id -> user_id (telegram_vinculos).
-- Desde entonces, el bot solo enseña a ese chat los datos de esa cuenta.
--
-- La función bot-telegram lee y escribe estas tablas con la clave secreta que Supabase le pone
-- (nunca escrita en el código). La web solo ve y borra lo suyo (RLS).

-- 1. Los códigos de un solo uso (caducan a los 15 minutos)
create table if not exists public.telegram_codigos (
  codigo     text primary key,
  user_id    uuid not null default auth.uid() references auth.users (id) on delete cascade,
  caduca_en  timestamptz not null default now() + interval '15 minutes'
);
alter table public.telegram_codigos enable row level security;

drop policy if exists "telegram_codigos: crear lo mio" on public.telegram_codigos;
create policy "telegram_codigos: crear lo mio" on public.telegram_codigos
  for insert to authenticated with check (auth.uid() = user_id);

drop policy if exists "telegram_codigos: ver lo mio" on public.telegram_codigos;
create policy "telegram_codigos: ver lo mio" on public.telegram_codigos
  for select to authenticated using (auth.uid() = user_id);

grant select, insert on public.telegram_codigos to authenticated;

-- 2. Qué chat de Telegram es de qué cuenta (un chat = una cuenta; una cuenta = un chat)
create table if not exists public.telegram_vinculos (
  chat_id       bigint primary key,
  user_id       uuid not null unique references auth.users (id) on delete cascade,
  vinculado_en  timestamptz not null default now()
);
alter table public.telegram_vinculos enable row level security;

drop policy if exists "telegram_vinculos: ver lo mio" on public.telegram_vinculos;
create policy "telegram_vinculos: ver lo mio" on public.telegram_vinculos
  for select to authenticated using (auth.uid() = user_id);

drop policy if exists "telegram_vinculos: desvincular lo mio" on public.telegram_vinculos;
create policy "telegram_vinculos: desvincular lo mio" on public.telegram_vinculos
  for delete to authenticated using (auth.uid() = user_id);

grant select, delete on public.telegram_vinculos to authenticated;

-- 3. La función bot-telegram entra con la clave secreta (rol service_role). En los proyectos nuevos
--    de Supabase ese rol no tiene permisos por defecto en las tablas creadas con SQL: sin esto, 403
--    (42501, "permission denied"). Solo lectura en ventas e inventario: el bot no puede cambiarlos.
grant select, insert, delete on public.telegram_codigos to service_role;
grant select, insert, delete on public.telegram_vinculos to service_role;
grant select on public.ventas_empresa to service_role;
grant select on public.inventario to service_role;

-- Comprobación: dos filas, las dos con RLS activada (rowsecurity = true)
select tablename, rowsecurity from pg_tables
where schemaname = 'public' and tablename in ('telegram_codigos', 'telegram_vinculos');
