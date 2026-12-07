# Agente Perry · copiloto de compras para pymes

Agente Perry avisa al responsable de compras de una pyme de **cuándo y cuánto pedir** de cada producto. Cada empresa sube sus ventas e inventario por CSV en su propio formato; un modelo de machine learning predice el consumo de la semana siguiente y el código calcula el punto de pedido y la cantidad. Se consulta en la web, desde un asistente de IA (MCP) o hablando con un bot de Telegram. **Recomienda; la persona decide.**

Proyecto del Módulo 10 del Máster en Business Analytics e IA (Inesdi), noviembre-diciembre de 2026.

## Las piezas

| Pieza | URL | Código |
|---|---|---|
| Web (Vercel) | https://agente-perry-web-six.vercel.app | `web/index.html` |
| Datos y login (Supabase) | https://qmdhgytdlrrnizolpuyz.supabase.co | `sql/` |
| Modelo como API (Render) | https://agente-perry.onrender.com (`/health`, `/docs`, `/predict`, `/predict/lote`) | `modelo/main.py`, `modelo/entrenar.py`, `modelo/pistas.py` |
| Servidor MCP con token (Render) | https://agente-perry.onrender.com/mcp | `modelo/servidor_mcp.py` |
| MCP de cada empresa, con login (Supabase) | https://qmdhgytdlrrnizolpuyz.supabase.co/functions/v1/mcp-empresa | `supabase/functions/mcp-empresa/` |
| Aviso diario por Telegram, 08:00 (Supabase + pg_cron) | función `aviso-diario` | `supabase/functions/aviso-diario/`, `sql/04_semanas_publicadas.sql` |
| Agente que usa el MCP (Supabase) | función `agente-mcp` | `supabase/functions/agente-mcp/` |
| Bot que conversa con cada empresa (Telegram) | https://t.me/AndresggBot | `supabase/functions/bot-telegram/`, `sql/05_telegram.sql` |

## La arquitectura

```mermaid
flowchart LR
    U["Empresa<br/>(navegador)"] -->|"login y CSV"| WEB["Web<br/>Vercel"]
    WEB -->|"lee y guarda<br/>(llave publicable + RLS)"| DB[("Supabase<br/>ventas_semanales<br/>ventas_empresa · inventario")]
    WEB -->|"/predict/lote"| API["Modelo<br/>FastAPI en Render"]

    IA["Asistente de IA<br/>(Claude Code)"] -->|"token"| MCP["MCP<br/>/mcp en Render"]
    MCP -->|"buscar_ventas"| DB
    MCP -->|"predecir_consumo"| API
    IA -->|"login de la empresa"| MCPE["mcp-empresa<br/>Edge Function"]
    MCPE -->|"RLS: solo lo suyo"| DB
    MCPE --> API

    CRON["pg_cron<br/>08:00"] -->|"AGENTE_TOKEN"| AVISO["aviso-diario<br/>Edge Function"]
    AVISO --> DB
    AVISO --> API
    AGM["agente-mcp<br/>Edge Function"] -->|"token"| MCP
    AVISO -->|"aviso"| TG["Telegram"]
    AGM -->|"aviso"| TG
    AVISO -.->|"entrada del mensaje"| GEM["Gemini"]
    AGM -.-> GEM

    TG <-->|"webhook + secreto"| BOT["bot-telegram<br/>Edge Function"]
    BOT -->|"solo la cuenta<br/>vinculada al chat"| DB
    BOT --> API
    BOT -.->|"texto libre"| GEM
```

Las flechas de puntos son Gemini: solo redacta. Las cifras salen del modelo y la regla la aplica el código.

## Los datos

- **Online Retail II** (UCI, [CC BY 4.0](https://archive.ics.uci.edu/dataset/502/online+retail+ii)): ventas reales de una tienda online británica, 2009-2011. Con ellas se entrena y se evalúa el modelo (`datos/entrenamiento.csv`, 261 productos) y se hace la demo (`datos/ventas_semanales.csv`, 20 productos). Sin `Customer ID`.
- **Los datos de cada empresa**, que sube por CSV en la web. En `datos/ficticios/` hay tres empresas inventadas en formatos distintos para probar (ferretería, panadería y autopartes). Son ficticios y están marcados como tales.

## El modelo

`HistGradientBoostingRegressor` de scikit-learn. Predice las unidades de la semana siguiente **en proporción a la media de las 8 semanas anteriores**, con pistas que solo usan semanas pasadas (`modelo/pistas.py`, el mismo archivo en el entrenamiento y en la API). Examen: las últimas 26 semanas, que no ve al entrenar. Error medio en los 20 productos de la demo: **244,8 uds. frente a 258,7** de repetir la media de 8 semanas (+5,4 %); gana en 15 de 20. Cifras en `modelo/metricas.json`.

## Cómo se arranca en local

Necesitas Python 3.13 y las claves de `.env.example` (los nombres; los valores no están en el repo).

```bash
cd modelo
python -m venv .venv
.venv/Scripts/activate        # Windows; en Mac o Linux: source .venv/bin/activate
pip install -r requirements.txt
# MCP_TOKEN en el entorno (ver .env.example), y después:
uvicorn main:app --reload     # API en http://localhost:8000, MCP en http://localhost:8000/mcp
python probar_mcp.py          # con MCP_URL=http://localhost:8000/mcp y MCP_TOKEN: termina en "Todo bien"
```

La web es un único `web/index.html`: se abre con cualquier servidor estático (`python -m http.server --directory web`). Lleva la URL de Supabase y la llave publicable, que es pública por diseño: lo que protege los datos es la RLS.

Las funciones de `supabase/functions/` se publican en Supabase (Edge Functions) y leen sus claves de los Secrets del proyecto. El SQL de las tablas, la seguridad y las vistas está en `sql/`, numerado en el orden en que se ejecuta.

## Seguridad

- Ninguna clave en el código ni en el historial de git (comprobado con búsquedas en todos los commits).
- RLS: cada empresa ve solo sus ventas y su inventario, en la web, en `mcp-empresa` y en el bot.
- El MCP de Render pide token; las funciones piden `AGENTE_TOKEN` o la cabecera secreta de Telegram.
- El bot solo responde al chat que le escribe, solo con la cuenta vinculada a ese chat y solo puede leer: sus herramientas no escriben y su rol solo tiene `select`.
