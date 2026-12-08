import pandas as pd
import numpy as np

INPUT_CSV = "nmpc_ceps_log.csv"
OUTPUT_CSV = "nmpc_ceps_log_clean.csv"

df = pd.read_csv(INPUT_CSV)

# 1. Eliminar espacios extra en nombres de columnas y en 'profile'
df.columns = [c.strip() for c in df.columns]
if "profile" in df.columns:
    df["profile"] = df["profile"].astype(str).str.strip()

# 2. Convertir columnas numéricas y descartar filas con NaN o infinitos
num_cols = [c for c in df.columns if c != "profile"]
for col in num_cols:
    df[col] = pd.to_numeric(df[col], errors="coerce")

df = df.replace([np.inf, -np.inf], np.nan).dropna(subset=num_cols)

# 3. Filtrar solo pasos válidos del solver (status == 0) y tiempo creciente
if "status" in df.columns:
    df = df[df["status"] == 0]

if "t_s" in df.columns:
    df = df.sort_values("t_s").drop_duplicates(subset=["t_s"], keep="last")

# 4. Guardar CSV limpio
df.to_csv(OUTPUT_CSV, index=False)

print(f"Filas originales: {len(pd.read_csv(INPUT_CSV))} -> Filas limpias: {len(df)}")
print(f"Guardado en: {OUTPUT_CSV}")