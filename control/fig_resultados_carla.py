"""
Figura de resultados del lazo NMPC en CARLA (corrida 3).
Uso: python fig_resultados_carla.py <ruta_csv> <png_salida>
"""
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

df = pd.read_csv(sys.argv[1])
df.columns = [c.strip() for c in df.columns]
df["profile"] = df["profile"].astype(str).str.strip()
t = df["t_s"]

fig, axes = plt.subplots(3, 1, figsize=(7, 5.2), sharex=True)
axes[0].plot(t, df["vx_mps"], color="#333333", lw=1)
axes[0].set_ylabel("vx (m/s)")
axes[1].plot(t, df["k_assist"], color="#2a6fdb", lw=1)
axes[1].set_ylabel("k_assist")
axes[1].set_ylim(0.25, 1.05)
axes[2].plot(t, df["Tm_u0"], color="#c2410c", lw=0.8)
axes[2].set_ylabel("Tm (N·m)")
axes[2].set_xlabel("Tiempo (s)")

# Bandas por perfil de conducción
changes = df.index[df["profile"] != df["profile"].shift()].tolist() + [len(df)]
for i in range(len(changes) - 1):
    a, b = changes[i], changes[i + 1] - 1
    name = df.loc[a, "profile"].split(" ")[0]
    for ax in axes:
        if i % 2:
            ax.axvspan(t[a], t[b], color="#000000", alpha=0.05, lw=0)
    if t[b] - t[a] > 4:
        axes[0].text((t[a] + t[b]) / 2, axes[0].get_ylim()[1] * 0.92, name,
                     ha="center", va="top", fontsize=7, color="#555555")
for ax in axes:
    ax.grid(alpha=0.3)
fig.tight_layout()
fig.savefig(sys.argv[2], dpi=200)
print("ok", changes)
