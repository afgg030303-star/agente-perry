"""Entrena el modelo de Agente Perry y lo compara con la predicción ingenua.

Output: unidades de un producto la semana siguiente (el modelo predice la proporción
respecto a la media de 8 semanas; se multiplica por esa media para volver a unidades).
Datos: datos/entrenamiento.csv (Online Retail II, 261 productos x 104 semanas).
Examen: las últimas 26 semanas, que el modelo no ve al aprender.
Listón: la media de las últimas 8 semanas (la regla que usa hoy el panel).

Uso (desde la raíz del repo de la app):
    modelo/.venv/Scripts/python modelo/entrenar.py
"""
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.pipeline import make_pipeline

from pistas import PISTAS, TOPE, construir_pistas

RAIZ = Path(__file__).resolve().parent.parent
SEMANAS_EXAMEN = 26

# 1. Datos y pistas.
ventas = pd.read_csv(RAIZ / "datos" / "entrenamiento.csv", dtype={"stock_code": str})
ventas = ventas.rename(columns={"stock_code": "producto"})[["producto", "semana", "unidades"]]
demo = pd.read_csv(RAIZ / "datos" / "ventas_semanales.csv", dtype={"stock_code": str})["stock_code"].unique()
filas = construir_pistas(ventas).dropna(subset=["r_objetivo", "r_lag4"])   # hacen falta 8 semanas previas con ventas

# 2. Aprender con lo antiguo, examinarse con lo reciente (corte por fecha, como en la vida real).
corte = filas["semana"].max() - pd.Timedelta(weeks=SEMANAS_EXAMEN - 1)
aprender, examen = filas[filas["semana"] < corte], filas[filas["semana"] >= corte]
print(f"Aprender: {len(aprender):,} filas, {aprender.semana.min().date()} a {aprender.semana.max().date()}")
print(f"Examen:   {len(examen):,} filas, {examen.semana.min().date()} a {examen.semana.max().date()}\n")


def nuevo_modelo():
    # loss="absolute_error": optimiza justo la métrica con la que lo juzgamos (MAE).
    return make_pipeline(HistGradientBoostingRegressor(
        loss="absolute_error", max_iter=300, learning_rate=0.05, min_samples_leaf=40, random_state=42))


modelo = nuevo_modelo().fit(aprender[PISTAS], aprender["r_objetivo"].clip(upper=TOPE))
examen = examen.assign(
    pred_modelo=np.maximum(modelo.predict(examen[PISTAS]) * examen["media8"], 0),
    pred_media8=examen["media8"],
    pred_semana_pasada=examen["lag1"],
)

# 3. Las dos cifras (y una regla más) en unidades: error medio absoluto.
def mae(d, col):
    return float((d["unidades"] - d[col]).abs().mean())

metricas = {}
for nombre, d in [("20 productos de la demo", examen[examen["producto"].isin(demo)]), ("261 productos", examen)]:
    m = {c: round(mae(d, f"pred_{c}"), 1) for c in ["modelo", "media8", "semana_pasada"]}
    m["mejora_vs_media8_%"] = round(100 * (m["media8"] - m["modelo"]) / m["media8"], 1)
    por = d.assign(e=(d.unidades - d.pred_modelo).abs(), r=(d.unidades - d.pred_media8).abs()).groupby("producto")[["e", "r"]].mean()
    m["productos_donde_gana"] = f"{int((por.e < por.r).sum())} de {len(por)}"
    m["venta_media_semanal"] = round(float(d["unidades"].mean()), 1)
    metricas[nombre] = m
    print(f"{nombre}: modelo {m['modelo']} uds | media 8 semanas {m['media8']} | semana pasada {m['semana_pasada']}"
          f" | mejora {m['mejora_vs_media8_%']:+} % | gana en {m['productos_donde_gana']} productos")

# 4. Modelo final: ya examinado, se reentrena con TODAS las semanas para predecir el futuro.
final = nuevo_modelo().fit(filas[PISTAS], filas["r_objetivo"].clip(upper=TOPE))
paquete = {"pipeline": final, "pistas": PISTAS, "metricas": metricas,
           "versiones": {"scikit-learn": sklearn.__version__, "pandas": pd.__version__}}
salida = Path(__file__).resolve().parent / "modelo.joblib"
joblib.dump(paquete, salida)
(salida.parent / "metricas.json").write_text(json.dumps(metricas, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"\nGuardado {salida.name}: {salida.stat().st_size / 1_000_000:.2f} MB (y metricas.json)")
