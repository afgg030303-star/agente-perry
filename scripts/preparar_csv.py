"""Prepara datos/ventas_semanales.csv a partir de Online Retail II (UCI, CC BY 4.0).

Uso: python scripts/preparar_csv.py RUTA/online_retail_II.xlsx datos/ventas_semanales.csv
"""
import sys

import pandas as pd

entrada, salida = sys.argv[1], sys.argv[2]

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

# 4. Los 20 productos: ventas en al menos 100 semanas, los de más unidades.
resumen = df.groupby("StockCode").agg(unidades=("Quantity", "sum"),
                                      semanas=("semana", "nunique"))
top20 = (resumen[resumen["semanas"] >= 100]
         .sort_values("unidades", ascending=False).head(20).index)
df = df[df["StockCode"].isin(top20)]

# 5. Unidades por producto y semana.
semanal = df.groupby(["StockCode", "semana"])["Quantity"].sum()

# 6. Todas las semanas completas: sin la primera (empieza en martes)
#    ni la última (acaba en viernes). Las que no tienen ventas valen 0.
todas = pd.period_range(df["semana"].min(), df["semana"].max(), freq="W-SUN")[1:-1]
rejilla = pd.MultiIndex.from_product([top20, todas], names=["StockCode", "semana"])
semanal = semanal.reindex(rejilla, fill_value=0).reset_index()

# 7. Nombre del producto (el primero que aparece) y formato final.
nombres = df.drop_duplicates("StockCode").set_index("StockCode")["Description"].str.strip()
semanal["descripcion"] = semanal["StockCode"].map(nombres)
semanal["semana"] = semanal["semana"].dt.start_time.dt.strftime("%Y-%m-%d")
semanal = semanal.rename(columns={"StockCode": "stock_code", "Quantity": "unidades"})
semanal.insert(0, "id", range(1, len(semanal) + 1))
semanal = semanal[["id", "stock_code", "descripcion", "semana", "unidades"]]

semanal.to_csv(salida, index=False)
print(f"{len(semanal)} filas, {semanal['stock_code'].nunique()} productos, "
      f"{semanal['semana'].nunique()} semanas, de {semanal['semana'].min()} "
      f"a {semanal['semana'].max()}")
print("Semanas con 0 unidades:", (semanal["unidades"] == 0).sum())
