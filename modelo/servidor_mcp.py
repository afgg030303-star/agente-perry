"""Servidor MCP de Agente Perry (sesión 4). Basado en la plantilla del curso
(curso/sesion-04/plantilla-mcp/servidor_mcp.py): se cambia solo lo marcado CAMBIA.

Dos herramientas, solo de lectura, para que un asistente de IA use el proyecto:

    buscar_ventas      lee la tabla pública ventas_semanales de Supabase (datos reales)
    predecir_consumo   lee el historial de un producto y llama al /predict de esta API

No es un servicio aparte: main.py lo monta en /mcp, dentro de la API del modelo.
Protección: un token en la variable de entorno MCP_TOKEN (cabecera Authorization: Bearer <token>).

Las cuatro trampas que la plantilla ya resuelve (no "arreglarlas"):
  1. mcp 2.x: la clase es MCPServer, no FastMCP. No instalar el paquete fastmcp.
  2. Este archivo NO se puede llamar mcp.py.
  3. En Render, RENDER_EXTERNAL_HOSTNAME en allowed_hosts (si no, 421).
  4. En main.py, el MCP se monta al final y su gestor arranca en el lifespan.
"""
import os
import secrets
from datetime import date, timedelta
from typing import Annotated, Literal

import httpx
from mcp.server.mcpserver import MCPServer  # trampa 1: MCPServer, no FastMCP
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import Field
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

# ======================================================================
# CAMBIA (hecho): mi Supabase. Los mismos dos valores que web/index.html.
# ======================================================================
# La clave PUBLICABLE: solo lee lo que la RLS deja leer a cualquiera (ventas_semanales).
# Las tablas de cada empresa (ventas_empresa, inventario) quedan fuera: la RLS las bloquea.
SUPABASE_URL = "https://qmdhgytdlrrnizolpuyz.supabase.co"
SUPABASE_KEY = "sb_publishable_3NYKbhcC50W55sPcz4RwHg_SLw1SelH"

# CAMBIA (hecho): qué lee buscar_ventas.
TABLA = "ventas_semanales"
COLUMNAS = "stock_code,descripcion,semana,unidades"
COLUMNA_NUMERO = "unidades"
PRIMERA_SEMANA, ULTIMA_SEMANA = date(2009, 12, 7), date(2011, 11, 28)   # lunes de la primera y la última
MIN_HISTORIAL = 8   # semanas que necesita el modelo (media de 8 semanas)

# La API del modelo: la de este mismo servicio (en local, puerto 8000; en Render, $PORT).
URL_MODELO = os.environ.get("URL_MODELO") or f"http://127.0.0.1:{os.environ.get('PORT', '8000')}"

mcp = MCPServer(
    name="agente-perry",
    instructions=(
        "Agente Perry ayuda a una pyme a decidir cuándo y cuánto pedir de cada producto. "
        "Datos: ventas semanales REALES de 20 productos de una tienda online británica de regalos "
        "(Online Retail II, UCI, CC BY 4.0), del 07/12/2009 al 28/11/2011; cada semana se nombra por su lunes. "
        "Usa buscar_ventas para saber qué se vendió, cuánto y cuándo, o para encontrar el código de un producto "
        "por su nombre. Usa predecir_consumo para estimar las unidades de una semana con el modelo. "
        "No inventes cifras: sácalas de las herramientas y di de cuál sale cada una."
    ),
)


# ---------- Ayudantes (no son herramientas: la IA no los ve) ----------

def _clave_secreta(clave: str) -> bool:
    """True si la clave de Supabase es secreta (sb_secret_ o una service_role antigua)."""
    if clave.startswith("sb_secret_"):
        return True
    if clave.startswith("eyJ"):  # las claves antiguas son un JWT: el rol va dentro
        import base64, json
        try:
            cuerpo = clave.split(".")[1]
            datos = json.loads(base64.urlsafe_b64decode(cuerpo + "=" * (-len(cuerpo) % 4)))
            return datos.get("role") == "service_role"
        except Exception:
            return False
    return False


if _clave_secreta(SUPABASE_KEY):
    raise RuntimeError(
        "SUPABASE_KEY es una clave SECRETA. El MCP solo puede usar la publicable "
        "(sb_publishable_... o anon). Cámbiala, y si ya la subiste a GitHub, "
        "genera otra en Supabase (Project Settings, API Keys)."
    )


def _leer_supabase(filtros: list[tuple[str, str]], desde: int = 0, hasta: int = 999) -> httpx.Response:
    """Lee TABLA por la API REST de Supabase (filas desde..hasta) y pide el total de filas que cumplen."""
    cabeceras = {"apikey": SUPABASE_KEY, "Prefer": "count=exact", "Range": f"{desde}-{hasta}"}
    try:
        respuesta = httpx.get(f"{SUPABASE_URL}/rest/v1/{TABLA}", params=filtros, headers=cabeceras, timeout=20)
    except httpx.HTTPError as error:
        raise ToolError(f"No he podido conectar con Supabase ({error}). Prueba otra vez en un momento.")
    if respuesta.status_code not in (200, 206):
        raise ToolError(f"Supabase ha dado un error {respuesta.status_code}: {respuesta.text[:300]}")
    return respuesta


def _leer_todas(filtros: list[tuple[str, str]]) -> list[dict]:
    """Supabase da 1.000 filas por petición como mucho: pide de 1.000 en 1.000 (la tabla tiene 2.080)."""
    filas, desde = [], 0
    while True:
        lote = _leer_supabase(filtros, desde, desde + 999).json()
        filas += lote
        if len(lote) < 1000:
            return filas
        desde += 1000


def _fecha(texto: str | None, nombre: str) -> date | None:
    if not texto:
        return None
    try:
        return date.fromisoformat(texto)
    except ValueError:
        raise ToolError(f"{nombre} tiene que ser una fecha AAAA-MM-DD, por ejemplo 2011-11-07. Has dado '{texto}'.")


# ---------- Las dos herramientas ----------
# La IA no lee el código: lee el nombre, el docstring y la descripción de cada parámetro.

@mcp.tool()
def buscar_ventas(
    texto: Annotated[
        str | None,
        Field(description="Parte del nombre (en inglés) o del código del producto, sin mirar mayúsculas. "
                          "Ejemplos reales: 'HEART', 'CAKE CASES', 'JUMBO BAG', '85123A'. Vacío = todos"),
    ] = None,
    desde: Annotated[str | None, Field(description="Primera semana a incluir, AAAA-MM-DD (datos desde 2009-12-07)")] = None,
    hasta: Annotated[str | None, Field(description="Última semana a incluir, AAAA-MM-DD (datos hasta 2011-11-28)")] = None,
    minimo: Annotated[int | None, Field(description="Mínimo de unidades vendidas en la semana", ge=0)] = None,
    maximo: Annotated[int | None, Field(description="Máximo de unidades vendidas en la semana", ge=0)] = None,
    orden: Annotated[
        Literal["mas_unidades", "menos_unidades", "mas_recientes", "mas_antiguas"],
        Field(description="Orden de las filas devueltas"),
    ] = "mas_unidades",
    limite: Annotated[int, Field(description="Cuántas filas semanales devolver como mucho", ge=1, le=20)] = 10,
) -> dict:
    """Busca ventas semanales reales de 20 productos de una tienda online británica (Online Retail II, 2009-2011).

    Úsala para saber qué se vendió, cuánto y cuándo, o para encontrar el código de un producto por su nombre.
    Devuelve cuántas semanas cumplen, un resumen por producto (semanas, unidades totales y media semanal,
    de mayor a menor) y las primeras filas (código, nombre, semana y unidades). Con el código se puede
    llamar a predecir_consumo.
    """
    inicio, fin = _fecha(desde, "desde"), _fecha(hasta, "hasta")
    filtros = [("select", COLUMNAS)]
    if texto:
        t = texto.replace(",", " ").replace("(", " ").replace(")", " ").strip()   # sin caracteres que rompan el filtro
        filtros.append(("or", f"(descripcion.ilike.*{t}*,stock_code.ilike.*{t}*)"))
    if inicio:
        filtros.append(("semana", f"gte.{inicio.isoformat()}"))
    if fin:
        filtros.append(("semana", f"lte.{fin.isoformat()}"))
    if minimo is not None:
        filtros.append((COLUMNA_NUMERO, f"gte.{minimo}"))
    if maximo is not None:
        filtros.append((COLUMNA_NUMERO, f"lte.{maximo}"))

    filas = _leer_todas(filtros)
    if not filas:
        return {"encontradas": 0, "aviso": "Ninguna semana cumple. Prueba con menos filtros o con otro texto "
                                           "(los nombres están en inglés; datos del 2009-12-07 al 2011-11-28)."}

    resumen = {}
    for f in filas:
        r = resumen.setdefault(f["stock_code"], {"producto": f["stock_code"], "descripcion": f["descripcion"],
                                                 "semanas": 0, "unidades_totales": 0})
        r["semanas"] += 1
        r["unidades_totales"] += f["unidades"]
    for r in resumen.values():
        r["media_semanal"] = round(r["unidades_totales"] / r["semanas"], 1)

    clave = {"mas_unidades": (lambda f: -f["unidades"]), "menos_unidades": (lambda f: f["unidades"]),
             "mas_recientes": (lambda f: tuple(-int(x) for x in f["semana"].split("-"))),
             "mas_antiguas": (lambda f: f["semana"])}[orden]
    return {
        "encontradas": len(filas),
        "resumen_por_producto": sorted(resumen.values(), key=lambda r: -r["unidades_totales"]),
        "filas": sorted(filas, key=clave)[:limite],
        "fuente": "Online Retail II (UCI, CC BY 4.0), tabla ventas_semanales",
    }


@mcp.tool()
def predecir_consumo(
    producto: Annotated[str, Field(description="Código del producto, tal cual. Ejemplos reales: '85123A' "
                                               "(portavelas de corazón blanco), '22197', '84077'. Si solo sabes "
                                               "el nombre, búscalo antes con buscar_ventas", min_length=1, max_length=20)],
    semana: Annotated[str | None, Field(description="Lunes de la semana a predecir, AAAA-MM-DD, entre 2010-02-01 y "
                                                    "2011-12-05. Vacío = 2011-12-05, la semana siguiente a los últimos datos. "
                                                    "Si es una semana pasada, también se devuelve lo que se vendió de verdad")] = None,
) -> dict:
    """Predice cuántas unidades de un producto se venderán en una semana, con el modelo de Agente Perry.

    Lee el historial real del producto y se lo pasa al modelo (boosting de scikit-learn). En el examen se
    equivocó de media unas 245 uds./semana en estos productos, un 5 % menos que repetir la media de las
    8 semanas anteriores: es una estimación, no una cifra exacta. Si la semana es pasada, compara con lo real.
    Devuelve también variacion_vs_media8_pct: cuánto sube (+) o baja (-) la previsión respecto a la media de
    las 8 semanas anteriores, en porcentaje y ya calculado.
    """
    objetivo = _fecha(semana, "semana") or (ULTIMA_SEMANA + timedelta(weeks=1))
    if objetivo.weekday() != 0:
        raise ToolError(f"La semana se indica con su lunes. El lunes de esa semana es "
                        f"{(objetivo - timedelta(days=objetivo.weekday())).isoformat()}.")
    primera_posible = PRIMERA_SEMANA + timedelta(weeks=MIN_HISTORIAL)
    ultima_posible = ULTIMA_SEMANA + timedelta(weeks=1)
    if not primera_posible <= objetivo <= ultima_posible:
        raise ToolError(f"Solo puedo predecir semanas entre {primera_posible} y {ultima_posible}: los datos acaban "
                        f"el {ULTIMA_SEMANA} y el modelo necesita {MIN_HISTORIAL} semanas previas.")

    historial = _leer_todas([("select", "semana,unidades,descripcion"),
                             ("stock_code", f"eq.{producto.strip()}"), ("order", "semana.asc")])
    if not historial:
        raise ToolError(f"No hay ningún producto con el código '{producto}'. Busca el código con buscar_ventas "
                        "(por ejemplo, texto='HEART').")
    antes = [h["unidades"] for h in historial if h["semana"] < objetivo.isoformat()][-260:]
    real = next((h["unidades"] for h in historial if h["semana"] == objetivo.isoformat()), None)

    entrada = {"producto": producto.strip(), "semana": objetivo.isoformat(), "ventas": antes}
    try:
        respuesta = httpx.post(f"{URL_MODELO}/predict", json=entrada, timeout=90)  # Render gratis tarda en despertar
    except httpx.HTTPError:
        raise ToolError("La API del modelo no responde. Si está en Render gratis, puede estar despertando: "
                        "prueba otra vez en un minuto.")
    if respuesta.status_code == 422:
        raise ToolError(f"El modelo no acepta estos datos: {respuesta.json().get('detail')}")
    if respuesta.status_code != 200:
        raise ToolError(f"La API del modelo ha dado un error {respuesta.status_code}. Prueba otra vez en un momento.")
    p = respuesta.json()
    resultado = {
        "producto": producto.strip(),
        "descripcion": historial[0]["descripcion"],
        "semana": objetivo.isoformat(),
        "unidades_previstas": p["unidades_previstas"],
        "media_8_semanas_anteriores": p["media8"],
        # Ya calculada para que la IA no tenga que dividir: -58.9 = un 58,9 % menos que la media de 8 semanas.
        "variacion_vs_media8_pct": round((p["unidades_previstas"] / p["media8"] - 1) * 100, 1) if p["media8"] > 0 else None,
        "semanas_de_historial_usadas": len(antes),
        "aviso": "Estimación del modelo (error medio en el examen: ~245 uds./semana en estos productos).",
    }
    if p.get("nota"):
        resultado["nota_del_modelo"] = p["nota"]
    if real is not None:
        resultado["unidades_reales"] = real
        resultado["error"] = round(p["unidades_previstas"] - real, 1)
    return resultado


# ---------- El token y la aplicación web del MCP (sin tocar: igual que la plantilla) ----------

def error_de_token(cabecera: str | None) -> str | None:
    """Devuelve un mensaje si falta el token o no es el bueno; None si todo está bien."""
    token = os.environ.get("MCP_TOKEN", "")
    if not token:
        return "El servidor no tiene token: falta la variable de entorno MCP_TOKEN."
    if not cabecera:
        return "Falta el token. Manda la cabecera  Authorization: Bearer <tu token>."
    if not secrets.compare_digest(cabecera.encode(), f"Bearer {token}".encode()):
        return "El token no es correcto. Revisa la cabecera Authorization en la configuración de tu asistente."
    return None


class PideToken(BaseHTTPMiddleware):
    """Solo /mcp pide token: /health, /info y /predict siguen abiertos para tu web."""

    async def dispatch(self, request, call_next):
        if request.url.path.startswith("/mcp"):
            error = error_de_token(request.headers.get("authorization"))
            if error:
                return JSONResponse(status_code=401, content={"error": error})
        return await call_next(request)


app_mcp = mcp.streamable_http_app(
    stateless_http=True,  # sin sesiones en memoria: Render gratis se duerme y las perdería
    json_response=True,   # respuestas JSON normales, sin streaming
    transport_security=TransportSecuritySettings(
        allowed_hosts=["localhost:*", "127.0.0.1:*", os.environ.get("RENDER_EXTERNAL_HOSTNAME", "localhost")],
    ),
)
app_mcp.add_middleware(PideToken)
