"""Genera CSV FICTICIOS de 4 empresas inventadas, cada una con un formato distinto,
para probar que Agente Perry se adapta a cualquier archivo. Nada de esto es real."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(42)
FIN = pd.Timestamp("2026-11-22")          # domingo: la última semana completa
INICIO = FIN - pd.Timedelta(weeks=104) + pd.Timedelta(days=1)
dias = pd.date_range(INICIO, FIN, freq="D")


def consumo_diario(base, estacional=0.0, pico_mes=None, tendencia=0.0, ruido=0.35, laborables=True):
    """Unidades por día: base × estacionalidad × tendencia × ruido. 0 en festivos/fines de semana."""
    t = np.arange(len(dias)) / len(dias)
    est = 1 + estacional * np.cos(2 * np.pi * (dias.dayofyear - (pico_mes or 1) * 30.4) / 365)
    media = base * est * (1 + tendencia * t)
    uds = rng.poisson(np.maximum(media * rng.lognormal(0, ruido, len(dias)), 0))
    cerrado = ((dias.month == 12) & (dias.day >= 24)) | ((dias.month == 1) & (dias.day <= 1))
    if laborables:
        cerrado |= dias.dayofweek >= 5
    uds[cerrado] = 0
    return uds


# ---------------------------------------------------------------- 1. Autopartes (ERP en inglés)
# Materias primas de un fabricante de autopartes. Coma, fechas ISO con hora, una fila por salida de almacén.
mp = [("MP-ACE-001", "Bobina acero laminado (kg)", 900, 0.15, 3, 0.25, 2.10),
      ("MP-ALU-014", "Lingote aluminio 6061 (kg)", 350, 0.10, 6, 0.10, 3.80),
      ("MP-TOR-M8", "Tornillo M8x25 (ud)", 4000, 0.05, 1, 0.00, 0.04),
      ("MP-JUN-220", "Junta tórica 22mm (ud)", 1500, 0.20, 9, -0.15, 0.12),
      ("MP-PIN-NEG", "Pintura epoxi negra (l)", 60, 0.30, 4, 0.05, 9.50),
      ("MP-CAU-070", "Caucho EPDM 70 (kg)", 220, 0.10, 2, 0.30, 4.20)]
filas = []
for sku, nombre, base, est, pico, tend, coste in mp:
    uds = consumo_diario(base / 5, est, pico, tend)
    for d, u in zip(dias, uds):
        # cada día, el consumo sale en 1-3 movimientos de almacén
        if u == 0:
            continue
        partes = rng.multinomial(u, [1 / 3] * 3)
        for p in partes[partes > 0]:
            hora = pd.Timedelta(hours=int(rng.integers(6, 22)), minutes=int(rng.integers(0, 60)))
            filas.append({"order_date": (d + hora).strftime("%Y-%m-%d %H:%M:%S"), "sku": sku,
                          "item_name": nombre, "qty": int(p), "unit_cost": coste, "warehouse": "WH-01"})
# algunas devoluciones al proveedor (cantidad negativa)
for _ in range(40):
    s = mp[rng.integers(len(mp))]
    d = dias[rng.integers(len(dias))]
    filas.append({"order_date": d.strftime("%Y-%m-%d 12:00:00"), "sku": s[0], "item_name": s[1],
                  "qty": -int(rng.integers(5, 50)), "unit_cost": s[6], "warehouse": "WH-01"})
auto = pd.DataFrame(filas).sort_values("order_date")
auto.to_csv(out / "autopartes_ventas.csv", index=False)

pd.DataFrame({"SKU": [m[0] for m in mp],
              "On Hand": [1800, 5200, 41000, 600, 900, 1300],
              "Lead Time (weeks)": [2, 4, 1, 3, 2, 3],
              "Order Cost": [120, 150, 40, 60, 80, 90],
              "Holding Cost per Unit-Week": [0.02, 0.05, 0.0005, 0.002, 0.15, 0.06]}
             ).to_csv(out / "autopartes_inventario.csv", index=False)

# ---------------------------------------------------------------- 2. Ferretería (Excel en español)
# Punto y coma, fechas DD/MM/AAAA, decimales con coma, una fila por día y artículo.
ferr = [("F-1001", "Cinta americana 50 m", 30, 0.10, 6), ("F-1002", "Tornillos madera 4x40 (caja)", 45, 0.05, 1),
        ("F-1003", "Silicona transparente", 25, 0.35, 5), ("F-1004", "Pala de nieve", 6, 0.90, 1),
        ("F-1005", "Manguera jardín 15 m", 8, 0.85, 6), ("F-1006", "Bombilla LED E27", 40, 0.20, 11),
        ("F-1007", "Guantes de trabajo", 22, 0.15, 10), ("F-1008", "Pintura blanca 4 l", 12, 0.40, 4)]
filas = []
for ref, nombre, base, est, pico in ferr:
    uds = consumo_diario(base, est, pico, laborables=False)
    precio = round(float(rng.uniform(2, 30)), 2)
    for d, u in zip(dias, uds):
        if u > 0 and d.dayofweek != 6:   # cierra los domingos
            filas.append({"Fecha": d.strftime("%d/%m/%Y"), "Referencia": ref, "Artículo": nombre,
                          "Cantidad": int(u), "Precio": f"{precio:.2f}".replace(".", ",")})
ferreteria = pd.DataFrame(filas)
ferreteria.to_csv(out / "ferreteria_ventas.csv", index=False, sep=";", encoding="utf-8")

pd.DataFrame({"Referencia": [f[0] for f in ferr],
              "Existencias": [400, 120, 60, 15, 200, 300, 90, 25],
              "Plazo entrega (semanas)": [1, 1, 2, 3, 2, 1, 2, 2],
              "Coste pedido": ["25,00", "25,00", "25,00", "40,00", "30,00", "25,00", "25,00", "30,00"],
              "Coste almacén": ["0,02", "0,03", "0,02", "0,50", "0,20", "0,01", "0,01", "0,10"]}
             ).to_csv(out / "ferreteria_inventario.csv", index=False, sep=";")

# ---------------------------------------------------------------- 3. Panadería (TPV americano)
# Fechas MM/DD/YYYY, nombres de producto en vez de códigos, una fila por día.
pan = [("Baguette", 120, 0.05, 1), ("Croissant", 80, 0.10, 1), ("Roscón de Reyes", 3, 3.0, 1),
       ("Pan integral", 50, 0.05, 1), ("Magdalenas (pack 6)", 35, 0.15, 10)]
filas = []
for nombre, base, est, pico in pan:
    uds = consumo_diario(base, est, pico, laborables=False, ruido=0.2)
    for d, u in zip(dias, uds):
        filas.append({"Date": d.strftime("%m/%d/%Y"), "Product": nombre, "Units Sold": int(u)})
pd.DataFrame(filas).to_csv(out / "panaderia_ventas.csv", index=False)

pd.DataFrame({"Product": [p[0] for p in pan], "Stock": [300, 150, 0, 40, 120], "Lead time": [1, 1, 2, 1, 1],
              "Order cost": [15, 15, 20, 15, 15], "Holding cost": [0.10, 0.12, 0.40, 0.08, 0.05]}
             ).to_csv(out / "panaderia_inventario.csv", index=False)

# ---------------------------------------------------------------- 4. Archivo con errores
# Para comprobar que la app descarta lo que no vale y lo cuenta bien.
errores = pd.DataFrame([
    {"fecha": "2026-11-02", "producto": "X-1", "unidades": "10"},
    {"fecha": "2026-11-03", "producto": "X-1", "unidades": "5,5"},     # decimal con coma: vale (se redondea en la semana)
    {"fecha": "2026-11-09", "producto": "X-1", "unidades": "7"},
    {"fecha": "31/02/2026", "producto": "X-1", "unidades": "3"},       # fecha imposible
    {"fecha": "ayer", "producto": "X-1", "unidades": "3"},             # fecha que no es fecha
    {"fecha": "2026-11-10", "producto": "", "unidades": "4"},          # sin producto
    {"fecha": "2026-11-10", "producto": "X-2", "unidades": "-2"},      # devolución
    {"fecha": "2026-11-11", "producto": "X-2", "unidades": "muchas"},  # no es número
    {"fecha": "2026-11-12", "producto": "X-2", "unidades": "0"},       # cero
    {"fecha": "2026-11-16", "producto": "X-2", "unidades": "1.250"},   # 1.250 → sin coma: 1,25 (ojo)
    {"fecha": "2026-11-17", "producto": "X-2", "unidades": "8"},
])
errores.to_csv(out / "errores_ventas.csv", index=False)

(out / "LEEME.txt").write_text(
    "DATOS FICTICIOS generados con scripts/ficticios.py (semilla 42) para probar Agente Perry.\n"
    "No son datos reales de ninguna empresa. No usarlos como resultado del proyecto.\n", encoding="utf-8")


# ---------------------------------------------------------------- Lo que debería calcular la app
def esperado(df, col_fecha, fmt, col_prod, col_uds):
    d = df.copy()
    d["f"] = pd.to_datetime(d[col_fecha], format=fmt, errors="coerce").dt.normalize()
    d["u"] = pd.to_numeric(d[col_uds].astype(str).str.replace(",", "."), errors="coerce")
    ok = d["f"].notna() & (d["u"] > 0) & d[col_prod].astype(str).str.strip().ne("")
    v = d[ok].assign(semana=lambda x: x["f"] - pd.to_timedelta(x["f"].dt.dayofweek, unit="D"))
    g = v.groupby([col_prod, "semana"])["u"].sum()
    return len(d), int(ok.sum()), len(g), v[col_prod].nunique()


for nombre, df, args in [
    ("autopartes_ventas.csv", auto, ("order_date", "%Y-%m-%d %H:%M:%S", "sku", "qty")),
    ("ferreteria_ventas.csv", ferreteria, ("Fecha", "%d/%m/%Y", "Referencia", "Cantidad")),
    ("panaderia_ventas.csv", pd.read_csv(out / "panaderia_ventas.csv"), ("Date", "%m/%d/%Y", "Product", "Units Sold")),
]:
    n, ok, semanas, prods = esperado(df, *args)
    print(f"{nombre}: {n} filas, {ok} válidas, {n - ok} descartadas -> {semanas} semanas de {prods} productos")
