-- 04_semanas_publicadas.sql · Agente Perry · Sesión 5
-- La vista que lee mi agente programado (aviso-diario). No cambia ventas_semanales.
--
-- Mis datos son históricos: hoy no "llega" nada. Esta vista hace que cada mañana, a las
-- 7:00 de Madrid, "llegue" una de las 26 semanas del examen del modelo (06/06/2011 a
-- 28/11/2011), las que el modelo NO vio al entrenar: sin fuga de datos.
-- La primera llega el 02/12/2026 y la última el 27/12/2026.
--
-- Una fila por producto y semana a predecir, con lo que pide mi /predict:
--   semana  -> el lunes de la semana a predecir
--   ventas  -> las unidades de las semanas ANTERIORES, de la más antigua a la más reciente
-- Pegar entero en el SQL Editor de Supabase y pulsar Run.

create or replace view public.semanas_publicadas with (security_invoker = true) as
with examen as (                                   -- las 26 semanas del examen, en orden
  select semana, (row_number() over (order by semana) - 1)::int as dia
  from (select distinct semana from public.ventas_semanales where semana >= date '2011-06-06') s
)
select
  v.stock_code,
  v.descripcion,
  v.semana,
  (select array_agg(h.unidades order by h.semana)  -- el historial ANTERIOR a esa semana
     from public.ventas_semanales h
    where h.stock_code = v.stock_code and h.semana < v.semana) as ventas,
  ((date '2026-12-02' + time '07:00') at time zone 'Europe/Madrid') + e.dia * interval '1 day' as publicado_en
from public.ventas_semanales v
join examen e using (semana)
where ((date '2026-12-02' + time '07:00') at time zone 'Europe/Madrid') + e.dia * interval '1 day' <= now();

-- security_invoker: la vista respeta la RLS de ventas_semanales (lectura pública).
grant select on public.semanas_publicadas to anon, authenticated;

-- Comprobación: hoy (02/12/2026) tiene que dar 20 filas, de la semana 2011-06-06,
-- cada una con 78 semanas de historial.
select count(*) as filas, min(semana) as semana, min(cardinality(ventas)) as semanas_historial
from public.semanas_publicadas;
