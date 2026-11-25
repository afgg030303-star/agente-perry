"""Prepara los CSV del proyecto a partir de Online Retail II (UCI, CC BY 4.0).

- datos/ventas_semanales.csv: los 20 productos de la demo (se suben a Supabase).
- datos/entrenamiento.csv: los productos con ventas en al menos 100 semanas
  (para entrenar el modelo; ver modelo/entrenar.py).

Uso: python scripts/preparar_csv.py RUTA/online_retail_II.xlsx datos/ventas_semanales.csv datos/entrenamiento.csv
"""
import sys

import pandas as pd

entrada, salida_demo, salida_entreno = sys.argv[1], sys.argv[2], sys.argv[3]

# 1. Leer las dos hojas del Excel (una por año) y juntarlas.
hojas = pd.read_excel(entrada, sheet_name=None, dtype={"Invoice": str, "StockCode": str})
df = pd.concat(hojas.values(), ignore_index=True)
df = df.drop(columns=["Customer ID"])  # dato personal que no necesitamos

# 2. Limpiar: fuera cancelaciones, cantidades o precios <= 0,
#    códigos que no son productos (sin ningún dígito) y duplicados exactos.
cancelada = df["Invoice"].str.upper().str.startswith("C")
no_producto = ~df["StockCode"].str.contains(r"\d")
df = df[~cancelada & (df["Quantity"] > 0) & (df["Price"] > 0) & ~no_producto]
df = df.drop_duplicates()

# 3. Semana de lunes a domingo.
df["semana"] = df["InvoiceDate"].dt.to_period("W-SUN")

# 4. Todas las semanas completas: sin la primera (empieza en martes)
#    ni la última (acaba en viernes).
todas = pd.period_range(df["semana"].min(), df["semana"].max(), freq="W-SUN")[1:-1]

# 5. Productos: con ventas en al menos 100 semanas; los 20 de más unidades son la demo.
resumen = df.groupby("StockCode").agg(unidades=("Quantity", "sum"),
                                      semanas=("semana", "nunique"))
con100 = resumen[resumen["semanas"] >= 100].sort_values("unidades", ascending=False).index
top20 = con100[:20]
nombres = df.drop_duplicates("StockCode").set_index("StockCode")["Description"].str.strip()


def semanal(codigos):
    """Unidades por producto y semana; las semanas sin ventas valen 0."""
    s = df[df["StockCode"].isin(codigos)].groupby(["StockCode", "semana"])["Quantity"].sum()
    rejilla = pd.MultiIndex.from_product([codigos, todas], names=["StockCode", "semana"])
    s = s.reindex(rejilla, fill_value=0).reset_index()
    s["descripcion"] = s["StockCode"].map(nombres)
    s["semana"] = s["semana"].dt.start_time.dt.strftime("%Y-%m-%d")
    return s.rename(columns={"StockCode": "stock_code", "Quantity": "unidades"})


for codigos, salida in [(top20, salida_demo), (con100, salida_entreno)]:
    t = semanal(codigos)
    t.insert(0, "id", range(1, len(t) + 1))
    t = t[["id", "stock_code", "descripcion", "semana", "unidades"]]
    t.to_csv(salida, index=False)
    print(f"{salida}: {len(t)} filas, {t['stock_code'].nunique()} productos, "
          f"{t['semana'].nunique()} semanas, de {t['semana'].min()} a {t['semana'].max()}; "
          f"semanas con 0 unidades: {(t['unidades'] == 0).sum()}")
