"""Pistas (input) del modelo. Las usan entrenar.py y la API: así se calculan igual en los dos sitios.

Regla de oro (sin fuga de datos): para predecir la semana t solo se usa lo vendido hasta t-1.
Todo va dividido entre la media de las 8 semanas anteriores ("en proporción"), para que el
modelo aprenda un patrón común a productos que venden 20 o 2.000 unidades.
"""
import pandas as pd

# Las columnas que ve el modelo, en este orden.
PISTAS = [
    "r_lag1", "r_lag2", "r_lag3", "r_lag4",  # ventas de hace 1-4 semanas / media8
    "r_media4",                              # media de las 4 semanas anteriores / media8
    "r_desv8",                               # desviación de las 8 anteriores / media8 (lo irregular que es)
    "r_lag52", "r_media52",                  # hace un año y media del último año / media8 (estacionalidad)
    "semana_anio",                           # 1-53
    "navidad",                               # 1 si la semana empieza entre el 21/12 y el 01/01
]
TOPE = 5.0   # una semana con más de 5 veces su media se recorta al aprender (picos raros)


def construir_pistas(ventas: pd.DataFrame) -> pd.DataFrame:
    """ventas: columnas producto, semana (fecha del lunes) y unidades.
    Para predecir una semana futura, añade esa fila con unidades vacías (NaN):
    sus pistas salen solo de las semanas anteriores."""
    s = ventas.sort_values(["producto", "semana"]).copy()
    s["semana"] = pd.to_datetime(s["semana"])
    g = s.groupby("producto")["unidades"]
    anterior = lambda n, minimo=None: g.transform(lambda x: x.shift(1).rolling(n, min_periods=minimo or n).mean())

    s["media8"] = anterior(8)
    s["media4"] = anterior(4)
    s["media52"] = anterior(52, 26)
    s["desv8"] = g.transform(lambda x: x.shift(1).rolling(8).std())
    for k in (1, 2, 3, 4, 52):
        s[f"lag{k}"] = g.shift(k)

    base = s["media8"].where(s["media8"] > 0)          # sin ventas recientes no hay proporción
    for c in ["lag1", "lag2", "lag3", "lag4", "media4", "desv8", "lag52", "media52"]:
        s[f"r_{c}"] = s[c] / base
    s["semana_anio"] = s["semana"].dt.isocalendar().week.astype(int)
    md = s["semana"].dt.strftime("%m-%d")
    s["navidad"] = ((md >= "12-21") | (md <= "01-01")).astype(int)
    s["r_objetivo"] = s["unidades"] / base             # output, en proporción (vacío si no se conoce)
    return s
