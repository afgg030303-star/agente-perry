"""API del modelo de Agente Perry (FastAPI). Se publica en Render con Root Directory = modelo.

GET  /health        -> {"ok": true}
GET  /info          -> las cifras del examen (metricas.json)
POST /predict       -> unidades previstas de un producto la semana siguiente
POST /predict/lote  -> lo mismo para varios productos en una sola llamada (para el panel)

El usuario no conoce las "pistas" del modelo; conoce sus ventas semanales. La API recibe
ese historial y calcula las pistas con pistas.py, igual que en el entrenamiento.
"""
import json
from contextlib import asynccontextmanager                         # MCP 1
from datetime import date, timedelta
from pathlib import Path

import joblib
import pandas as pd
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator

from pistas import construir_pistas
from servidor_mcp import app_mcp, mcp                              # MCP 2

AQUI = Path(__file__).resolve().parent
PAQUETE = joblib.load(AQUI / "modelo.joblib")          # se carga una sola vez, al arrancar
METRICAS = json.loads((AQUI / "metricas.json").read_text(encoding="utf-8"))


@asynccontextmanager                                               # MCP 3: arranca el gestor del MCP
async def arranque(app):
    async with mcp.session_manager.run():
        yield


app = FastAPI(title="Agente Perry · modelo", lifespan=arranque,   # MCP 4
              description="Predice las unidades de un producto la semana siguiente a partir de su historial semanal. "
                          "En /mcp, el servidor MCP (con token).")

# CORS: solo mi web de Vercel y localhost (cualquier puerto) pueden llamar desde el navegador.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://agente-perry-web-six.vercel.app"],
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


class Historial(BaseModel):
    semana: date = Field(description="Lunes de la semana que se quiere predecir (AAAA-MM-DD)",
                         examples=["2011-12-05"])
    ventas: list[int] = Field(min_length=8, max_length=260,
                              description="Unidades vendidas cada semana ANTERIOR, de la más antigua a la más "
                                          "reciente (la última es la semana justo antes de 'semana'). Mínimo 8; "
                                          "con 52 o más el modelo usa también lo de hace un año.",
                              examples=[[640, 712, 598, 905, 1020, 1180, 1110, 980]])
    producto: str | None = Field(default=None, max_length=100, description="Opcional: se devuelve tal cual")

    @field_validator("ventas")
    @classmethod
    def sin_negativos(cls, v):
        if any(x < 0 for x in v):
            raise ValueError("las ventas no pueden ser negativas")
        return v

    @field_validator("semana")
    @classmethod
    def es_lunes(cls, v):
        if v.weekday() != 0:
            raise ValueError("la semana se indica con su lunes")
        return v


class Lote(BaseModel):
    productos: list[Historial] = Field(min_length=1, max_length=500)


def predecir(lista: list[Historial]) -> list[dict]:
    # Una tabla con el historial de cada producto + una fila vacía para la semana a predecir.
    filas = []
    for i, h in enumerate(lista):
        n = len(h.ventas)
        for k, u in enumerate(h.ventas):
            filas.append({"producto": i, "semana": h.semana - timedelta(weeks=n - k), "unidades": u})
        filas.append({"producto": i, "semana": h.semana, "unidades": None})
    p = construir_pistas(pd.DataFrame(filas))
    objetivo = p[p["unidades"].isna()].set_index("producto").sort_index()

    salida = []
    for i, h in enumerate(lista):
        f = objetivo.loc[[i]]
        media8 = float(f["media8"].iloc[0])
        if media8 <= 0:   # sin ventas en 8 semanas no hay base: el modelo no se aplica
            r, unidades, nota = 0.0, 0.0, "Sin ventas en las últimas 8 semanas: se prevé 0."
        else:
            r = max(float(PAQUETE["pipeline"].predict(f[PAQUETE["pistas"]])[0]), 0.0)
            unidades = r * media8
            nota = None if len(h.ventas) >= 53 else "Menos de 53 semanas de historial: sin el dato de hace un año."
        salida.append({"producto": h.producto, "semana": h.semana.isoformat(),
                       "unidades_previstas": round(unidades, 1), "proporcion_vs_media8": round(r, 3),
                       "media8": round(media8, 1), "nota": nota})
    return salida


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/info")
def info():
    return {"modelo": "HistGradientBoostingRegressor (loss=absolute_error), en proporción a la media de 8 semanas",
            "examen": "últimas 26 semanas de Online Retail II", "metricas": METRICAS,
            "versiones": PAQUETE["versiones"]}


@app.post("/predict")
def predict(h: Historial):
    return predecir([h])[0]


@app.post("/predict/lote")
def predict_lote(lote: Lote):
    return {"predicciones": predecir(lote.productos)}


app.mount("/", app_mcp)                                            # MCP 5: la ÚLTIMA línea (si va antes, tapa /health y /predict)
