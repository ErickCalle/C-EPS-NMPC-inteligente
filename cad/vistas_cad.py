"""
Vistas del ensamble C-EPS (isométrica, frontal, lateral y superior) a partir de los STL.
Uso: python vistas_cad.py <carpeta_stl> <png_salida>
"""
import sys
from pathlib import Path

import numpy as np
import trimesh
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

COLORES = {
    "01_volante": (0.15, 0.15, 0.15), "02_eje_superior": (0.6, 0.62, 0.66),
    "03_sensor_torsion": (0.85, 0.65, 0.1), "04_motor_reductor": (0.2, 0.4, 0.8),
    "05_eje_intermedio": (0.6, 0.62, 0.66), "06_pinon": (0.85, 0.3, 0.2),
    "07_cremallera_carcasa": (0.5, 0.5, 0.53), "08_bieletas": (0.3, 0.3, 0.3),
    "09_manguetas": (0.55, 0.45, 0.35), "10_ruedas_referencia": (0.75, 0.75, 0.75),
}
LUZ = np.array([0.4, -0.6, 0.7]) / np.linalg.norm([0.4, -0.6, 0.7])

# (título, elevación, azimut) — vehículo con +Y hacia adelante
VISTAS = [("Isométrica", 28, -128), ("Frontal (desde adelante)", 0, 90),
          ("Lateral izquierda", 0, 180), ("Superior", 90, -90)]


def cargar(carpeta):
    mallas = []
    for f in sorted(Path(carpeta).glob("*.stl")):
        m = trimesh.load_mesh(f)
        base = np.array(COLORES.get(f.stem, (0.6, 0.6, 0.6)))
        shade = 0.45 + 0.55 * np.clip(np.abs(m.face_normals @ LUZ), 0, 1)
        colores = np.clip(base[None, :] * shade[:, None] + 0.08, 0, 1)
        alpha = 0.18 if "ruedas" in f.stem else 1.0
        mallas.append((m.triangles, colores, alpha))
    return mallas


def main(carpeta, salida):
    mallas = cargar(carpeta)
    todos = np.vstack([t.reshape(-1, 3) for t, _, _ in mallas])
    lo, hi = todos.min(0), todos.max(0)
    centro, rango = (lo + hi) / 2, (hi - lo).max() / 2
    fig = plt.figure(figsize=(8, 6.4))
    for i, (titulo, elev, azim) in enumerate(VISTAS):
        ax = fig.add_subplot(2, 2, i + 1, projection="3d", proj_type="ortho")
        for tri, col, alpha in mallas:
            pc = Poly3DCollection(tri, facecolors=col, edgecolors="none", alpha=alpha)
            ax.add_collection3d(pc)
        for k, f in enumerate((ax.set_xlim, ax.set_ylim, ax.set_zlim)):
            f(centro[k] - rango, centro[k] + rango)
        ax.set_box_aspect((1, 1, 1), zoom=1.3 if i == 0 else 1.55)
        ax.view_init(elev=elev, azim=azim)
        ax.set_axis_off()
        ax.set_title(titulo, fontsize=9)
    fig.subplots_adjust(left=0, right=1, bottom=0, top=0.95, wspace=0, hspace=0.05)
    fig.savefig(salida, dpi=220)
    print("ok", salida)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
