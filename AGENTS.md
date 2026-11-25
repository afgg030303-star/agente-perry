# Agente Perry: copiloto de compras para pymes

## La idea
Con las ventas reales de una tienda online británica (Online Retail II, UCI) predigo
las unidades que se consumirán de cada producto la semana siguiente, para el
responsable de compras de una pyme. El agente propone cuándo y cuánto pedir;
ningún pedido se ejecuta sin autorización humana.

## Los datos
- Fuente: https://archive.ics.uci.edu/dataset/502/online+retail+ii (CC BY 4.0, citar).
- Columnas: Invoice, StockCode, Quantity, InvoiceDate, Price. `Customer ID` no se sube.
- Se predice: suma de Quantity por StockCode y semana (20 productos de la demo).
- Limpieza: fuera cancelaciones (Invoice con "C"), Quantity o Price <= 0,
  duplicados y códigos que no son productos (POST, AMAZONFEE...).
- Stock, plazos y costes no existen en el dataset: son de ejemplo (`es_ejemplo`).

## Carpetas
- `web/`: página pública en HTML estático, publicada en Vercel (Root Directory `web`).
- `datos/`: `ventas_semanales.csv` (20 productos, demo), `entrenamiento.csv` (261), `ficticios/` (inventados).
- `scripts/`: generan los CSV. `sql/`: SQL de Supabase (sesión 2).
- `modelo/`: `entrenar.py`, `pistas.py`, `modelo.joblib` (scikit-learn; entorno `.venv`).
- `api/`: FastAPI en Render que carga el modelo (sesión 3).
- `mcp/`: servidor MCP (sesión 4). `agente/`: agente y avisos por Telegram (sesiones 5 y 6).

## Reglas
- En español. Toda cifra sale de código ejecutado, nunca de memoria.
- Ninguna clave en el código: solo variables de entorno.
- Pasos pequeños; explícame el plan antes de cambiar archivos.
- Explica cada pieza para que yo pueda defenderla.
