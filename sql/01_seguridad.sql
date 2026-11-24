-- 01_seguridad.sql · Agente Perry · Sesión 2
-- Ejecutar UNA vez en Supabase: SQL Editor > New query > pegar > Run.
-- Requisito: la tabla ventas_semanales ya importada desde datos/ventas_semanales.csv.

-- ============================================================
-- 1. ventas_semanales: lectura pública
--    Son datos reales con licencia CC BY 4.0: cualquiera puede leerlos,
--    con o sin login. Nadie puede modificarlos desde la app
--    (no hay políticas de insert, update ni delete).
-- ============================================================
alter table public.ventas_semanales enable row level security;

create policy "ventas: lectura publica"
  on public.ventas_semanales
  for select
  to anon, authenticated
  using (true);

-- ============================================================
-- 2. inventario: lo que guarda cada usuario (un usuario = una empresa)
--    Stock, plazo y costes NO vienen del dataset: son valores de ejemplo
--    (es_ejemplo = true) hasta que una empresa suba los suyos.
-- ============================================================
create table public.inventario (
  id                          bigint generated always as identity primary key,
  user_id                     uuid not null default auth.uid()
                              references auth.users (id) on delete cascade,
  stock_code                  text not null,
  stock_actual                integer not null check (stock_actual >= 0),
  plazo_entrega_semanas       integer not null check (plazo_entrega_semanas > 0),
  coste_pedido                numeric(10, 2) not null check (coste_pedido >= 0),
  coste_almacen_unidad_semana numeric(10, 4) not null check (coste_almacen_unidad_semana >= 0),
  es_ejemplo                  boolean not null default true,
  creado_en                   timestamptz not null default now(),
  unique (user_id, stock_code)  -- una fila por producto y usuario
);

alter table public.inventario enable row level security;

-- Cada usuario ve, crea, cambia y borra solo sus filas.
create policy "inventario: ver lo mio"
  on public.inventario for select to authenticated
  using (auth.uid() = user_id);

create policy "inventario: crear lo mio"
  on public.inventario for insert to authenticated
  with check (auth.uid() = user_id);

create policy "inventario: cambiar lo mio"
  on public.inventario for update to authenticated
  using (auth.uid() = user_id)
  with check (auth.uid() = user_id);

create policy "inventario: borrar lo mio"
  on public.inventario for delete to authenticated
  using (auth.uid() = user_id);

-- ============================================================
-- 3. Permisos (grant): qué puede intentar cada rol.
--    La RLS de arriba decide después qué filas concretas.
--    anon = visitante sin login; authenticated = usuario con login.
-- ============================================================
grant select on public.ventas_semanales to anon, authenticated;
grant select, insert, update, delete on public.inventario to authenticated;
