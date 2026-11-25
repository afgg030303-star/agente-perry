-- 03_ventas_empresa.sql · Agente Perry · Sesión 2
-- Ventas de cada empresa, subidas por CSV desde la app.
-- Ejecutar UNA vez en Supabase: SQL Editor > New query > pegar > Run.

-- ============================================================
-- 1. ventas_empresa: el historial de ventas de cada usuario (= empresa),
--    ya sumado por semana. Cada fila es un producto en una semana.
-- ============================================================
create table public.ventas_empresa (
  id          bigint generated always as identity primary key,
  user_id     uuid not null default auth.uid()
              references auth.users (id) on delete cascade,
  producto    text not null,                          -- código o nombre que use la empresa
  descripcion text,                                   -- opcional
  semana      date not null,                          -- lunes de la semana
  unidades    integer not null check (unidades >= 0),
  creado_en   timestamptz not null default now(),
  unique (user_id, producto, semana)                  -- una fila por producto y semana
);

alter table public.ventas_empresa enable row level security;

-- Cada usuario ve, crea, cambia y borra solo sus ventas.
create policy "ventas_empresa: ver lo mio"
  on public.ventas_empresa for select to authenticated
  using (auth.uid() = user_id);

create policy "ventas_empresa: crear lo mio"
  on public.ventas_empresa for insert to authenticated
  with check (auth.uid() = user_id);

create policy "ventas_empresa: cambiar lo mio"
  on public.ventas_empresa for update to authenticated
  using (auth.uid() = user_id)
  with check (auth.uid() = user_id);

create policy "ventas_empresa: borrar lo mio"
  on public.ventas_empresa for delete to authenticated
  using (auth.uid() = user_id);

grant select, insert, update, delete on public.ventas_empresa to authenticated;

-- ============================================================
-- 2. inventario: mismo nombre de columna que en ventas_empresa.
--    "stock_code" era el nombre de Online Retail II; una empresa
--    cualquiera lo llamará "producto". Las filas que ya hay se conservan.
-- ============================================================
alter table public.inventario rename column stock_code to producto;
