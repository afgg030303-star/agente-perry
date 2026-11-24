-- 00_tabla_ventas.sql · Agente Perry · Sesión 2
-- Crea la tabla vacía, con los tipos correctos, ANTES de importar el CSV.
-- Orden: 1) ejecutar este archivo; 2) importar datos/ventas_semanales.csv
-- en la tabla desde el Table Editor; 3) ejecutar 01_seguridad.sql.

create table public.ventas_semanales (
  id          bigint primary key,           -- viene numerado en el CSV (1..2080)
  stock_code  text   not null,              -- texto: hay códigos con letra (85099B)
  descripcion text   not null,              -- nombre del producto
  semana      date   not null,              -- lunes de la semana (AAAA-MM-DD)
  unidades    integer not null check (unidades >= 0),
  unique (stock_code, semana)               -- una fila por producto y semana
);

-- RLS activada desde el principio: sin políticas, nadie la lee desde fuera
-- hasta ejecutar 01_seguridad.sql.
alter table public.ventas_semanales enable row level security;
