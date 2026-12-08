"""
Pilar 3 (Machine Learning) - MEC-650 Mecatrónica II
Regresión que imita al NMPC de la C-EPS: predice el torque de asistencia Tm
a partir del estado medido, usando los registros de CARLA.

Uso:
    python ml_tm_regresion.py <carpeta_con_csv> <carpeta_salida> [ar]

Con "ar" el modelo también recibe el Tm aplicado en el paso anterior
(variante autorregresiva: el controlador siempre conoce su última salida).

Entrenamiento: nmpc_ceps_log_1.csv y nmpc_ceps_log_2.csv
Prueba:        nmpc_ceps_log_3.csv (corrida completa no vista)
"""
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

BASE = ["vx_mps", "yaw_rate", "theta_h", "dtheta_h", "theta_m", "Th_Nm", "k_assist", "theta_h_ref"]
LAGGED = ["theta_h_ref", "theta_h", "dtheta_h", "Th_Nm"]  # señales con historia
N_LAGS = 5  # 5 muestras = 0,1 s de historia a 50 Hz
FEATURES = BASE + [f"{c}_lag{k}" for c in LAGGED for k in range(1, N_LAGS + 1)]
TARGET = "Tm_u0"
AR = len(sys.argv) > 3 and sys.argv[3] == "ar"
if AR:
    FEATURES = FEATURES + ["Tm_prev"]
DT_BUDGET_MS = 20.0  # periodo de muestreo del lazo (50 Hz)


def load(path):
    df = pd.read_csv(path)
    df.columns = [c.strip() for c in df.columns]
    df["profile"] = df["profile"].astype(str).str.strip()
    # Referencia de volante que recibe el NMPC (Main_Sim2.py: theta_h_ref = 1.22 * steer_cmd)
    df["theta_h_ref"] = (1.22 * df["steer_cmd"]).clip(-1.22, 1.22)
    # Historia corta: el NMPC y su filtro de salida dependen de las muestras anteriores
    for c in LAGGED:
        for k in range(1, N_LAGS + 1):
            df[f"{c}_lag{k}"] = df[c].shift(k)
    df["Tm_prev"] = df[TARGET].shift(1)
    df = df.replace([np.inf, -np.inf], np.nan).dropna(subset=FEATURES + [TARGET])
    return df[df["status"] == 0]


def main(data_dir, out_dir):
    data_dir, out_dir = Path(data_dir), Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    train = pd.concat([load(data_dir / f"nmpc_ceps_log_{i}.csv") for i in (1, 2)], ignore_index=True)
    test = load(data_dir / "nmpc_ceps_log_3.csv").reset_index(drop=True)
    Xtr, ytr = train[FEATURES].values, train[TARGET].values
    Xte, yte = test[FEATURES].values, test[TARGET].values
    print(f"Entrenamiento: {len(train)} muestras | Prueba: {len(test)} muestras")

    models = {
        "Regresión lineal": make_pipeline(StandardScaler(), LinearRegression()),
        "Random Forest": RandomForestRegressor(n_estimators=200, min_samples_leaf=3, random_state=0, n_jobs=1),
        "MLP (32-32)": make_pipeline(
            StandardScaler(),
            MLPRegressor(hidden_layer_sizes=(32, 32), max_iter=2000, early_stopping=True, random_state=0),
        ),
    }

    rows, preds = [], {}
    for name, model in models.items():
        model.fit(Xtr, ytr)
        yp = model.predict(Xte)
        # Tiempo de inferencia de UNA muestra, como se usaría en el lazo
        x1 = Xte[:1]
        reps = 200
        t0 = time.perf_counter()
        for _ in range(reps):
            model.predict(x1)
        t_ms = (time.perf_counter() - t0) / reps * 1000
        preds[name] = yp
        rows.append({
            "Modelo": name,
            "MSE (N·m²)": mean_squared_error(yte, yp),
            "MAE (N·m)": mean_absolute_error(yte, yp),
            "R²": r2_score(yte, yp),
            "Inferencia (ms)": t_ms,
        })

    metrics = pd.DataFrame(rows)
    metrics.to_csv(out_dir / "metricas_ml.csv", index=False, float_format="%.4f")
    print(metrics.to_string(index=False, float_format=lambda v: f"{v:.4f}"))

    # R² por perfil para el mejor modelo
    best = metrics.loc[metrics["R²"].idxmax(), "Modelo"]
    per_profile = []
    for prof, g in test.groupby("profile"):
        idx = g.index.values
        per_profile.append({
            "Perfil": prof, "Muestras": len(idx),
            "MAE (N·m)": mean_absolute_error(yte[idx], preds[best][idx]),
            "R²": r2_score(yte[idx], preds[best][idx]) if len(idx) > 1 else np.nan,
        })
    per_profile = pd.DataFrame(per_profile)
    per_profile.to_csv(out_dir / "metricas_por_perfil.csv", index=False, float_format="%.4f")
    print(f"\nMejor modelo: {best}\n" + per_profile.to_string(index=False, float_format=lambda v: f"{v:.4f}"))

    # Importancia de variables (Random Forest)
    rf = models["Random Forest"]
    imp = pd.Series(rf.feature_importances_, index=FEATURES).sort_values()
    imp.to_csv(out_dir / "importancia_variables.csv", header=["importancia"], float_format="%.4f")

    # Figuras
    t = test["t_s"].values
    fig, ax = plt.subplots(figsize=(9, 3.6))
    ax.plot(t, yte, lw=1.2, label="NMPC (referencia)", color="#333333")
    ax.plot(t, preds[best], lw=1.0, label=f"{best} (predicción)", color="#2a6fdb", alpha=0.85)
    ax.set_xlabel("Tiempo (s)")
    ax.set_ylabel("Tm (N·m)")
    ax.set_title("Torque de asistencia en la corrida de prueba", pad=24)
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=2, frameon=False)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(out_dir / "tm_real_vs_predicho.png", dpi=200)

    fig, ax = plt.subplots(figsize=(4.2, 4.2))
    ax.scatter(yte, preds[best], s=4, alpha=0.4, color="#2a6fdb")
    lim = [min(yte.min(), preds[best].min()), max(yte.max(), preds[best].max())]
    ax.plot(lim, lim, "--", color="#333333", lw=1)
    ax.set_xlabel("Tm NMPC (N·m)")
    ax.set_ylabel("Tm predicho (N·m)")
    ax.set_title(f"{best}: R² = {r2_score(yte, preds[best]):.3f}")
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(out_dir / "dispersion_tm.png", dpi=200)

    fig, ax = plt.subplots(figsize=(5, 3.2))
    imp = imp.tail(10)  # las 10 variables más influyentes
    ax.barh(imp.index, imp.values, color="#2a6fdb")
    ax.set_xlabel("Importancia (Random Forest)")
    fig.tight_layout()
    fig.savefig(out_dir / "importancia_variables.png", dpi=200)

    print(f"\nPresupuesto del lazo: {DT_BUDGET_MS} ms por paso. Resultados en {out_dir}")


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
