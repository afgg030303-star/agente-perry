-- 02_verificar.sql · Agente Perry · Sesión 2
-- Comprueba que la tabla, los datos y la seguridad están bien.
-- Ejecutar DESPUÉS de 00_tabla_ventas.sql, importar el CSV y 01_seguridad.sql.
-- Solo lee: no cambia nada. Cada fila dice qué se espera, qué hay y si está bien.
-- Los valores esperados salen de datos/ventas_semanales.csv, calculados con Python.

with comprobaciones (orden, comprobacion, esperado, obtenido) as (
  -- Datos
  select 1, 'Filas en ventas_semanales', '2080',
         (select count(*)::text from public.ventas_semanales)
  union all
  select 2, 'Productos distintos', '20',
         (select count(distinct stock_code)::text from public.ventas_semanales)
  union all
  select 3, 'Semanas distintas', '104',
         (select count(distinct semana)::text from public.ventas_semanales)
  union all
  select 4, 'Primera semana', '2009-12-07',
         (select min(semana)::text from public.ventas_semanales)
  union all
  select 5, 'Última semana', '2011-11-28',
         (select max(semana)::text from public.ventas_semanales)
  union all
  select 6, 'Filas con 0 unidades', '45',
         (select count(*)::text from public.ventas_semanales where unidades = 0)
  union all
  select 7, 'Suma total de unidades', '1094722',
         (select sum(unidades)::text from public.ventas_semanales)
  union all
  select 8, 'Ids de 1 a 2080', '1-2080',
         (select min(id)::text || '-' || max(id)::text from public.ventas_semanales)
  union all
  select 9, 'Valores vacíos', '0',
         (select count(*)::text from public.ventas_semanales
          where stock_code is null or descripcion is null
             or semana is null or unidades is null)
  union all
  -- Tipos de columna
  select 10, 'Tipo de stock_code', 'text',
         (select data_type from information_schema.columns
          where table_schema = 'public' and table_name = 'ventas_semanales'
            and column_name = 'stock_code')
  union all
  select 11, 'Tipo de semana', 'date',
         (select data_type from information_schema.columns
          where table_schema = 'public' and table_name = 'ventas_semanales'
            and column_name = 'semana')
  union all
  -- Seguridad
  select 12, 'RLS activada en ventas_semanales', 'true',
         (select relrowsecurity::text from pg_class
          where oid = 'public.ventas_semanales'::regclass)
  union all
  select 13, 'Políticas en ventas_semanales', '1',
         (select count(*)::text from pg_policies
          where schemaname = 'public' and tablename = 'ventas_semanales')
  union all
  select 14, 'Existe la tabla inventario', 'true',
         (select (to_regclass('public.inventario') is not null)::text)
  union all
  select 15, 'RLS activada en inventario', 'true',
         (select coalesce(max(relrowsecurity::text), 'no existe') from pg_class
          where oid = to_regclass('public.inventario'))
  union all
  select 16, 'Políticas en inventario', '4',
         (select count(*)::text from pg_policies
          where schemaname = 'public' and tablename = 'inventario')
  union all
  select 17, 'anon puede leer ventas_semanales', 'true',
         (select has_table_privilege('anon', 'public.ventas_semanales', 'select')::text)
  union all
  -- Supabase da por defecto permiso de escritura (grant) a anon; lo que
  -- impide escribir es que la RLS no tenga ninguna política de escritura.
  select 18, 'Políticas de escritura en ventas_semanales', '0',
         (select count(*)::text from pg_policies
          where schemaname = 'public' and tablename = 'ventas_semanales'
            and cmd in ('INSERT', 'UPDATE', 'DELETE', 'ALL'))
)
select orden,
       comprobacion,
       esperado,
       obtenido,
       case when esperado = obtenido then '✅' else '❌' end as ok
from comprobaciones
order by orden;
