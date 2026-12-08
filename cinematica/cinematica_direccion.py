"""
Pilar 2 (Cinemática directa e inversa) - MEC-650 Mecatrónica II
Cadena de dirección de la C-EPS: volante/columna (R) -> cremallera (P) -> mangueta (R).

Uso:
    python cinematica_direccion.py <carpeta_salida>

Parámetros:
  - Geometría del vehículo: valores nominales del Lincoln MKZ 2017 (vehículo usado en CARLA).
  - Geometría de la columna: valores de diseño propuestos, elegidos para que N = la / rp = 20
    (la relación que usa el solver NMPC). Se deben confirmar con el modelo CAD.
"""
import sys
from pathlib import Path

import numpy as np
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

# --- Vehículo (Lincoln MKZ 2017, valores nominales) ---
L = 2.850   # distancia entre ejes [m]
W = 1.580   # vía delantera [m]

# --- Columna y mecanismo (valores de diseño propuestos, a confirmar en CAD) ---
D1 = 0.600                  # largo de columna [m]
ALPHA_C = np.radians(25.0)  # inclinación de la columna [rad]
RP = 0.0075                 # radio primitivo del piñón [m]
LA = 0.150                  # largo del brazo de dirección [m]
LB = 0.300                  # largo de la bieleta [m]
N = LA / RP                 # relación de dirección (= 20)
DELTA_MAX = np.radians(35.0)  # ángulo máximo de rueda [rad]


def dh(theta, d, a, alpha):
    """Matriz homogénea de Denavit-Hartenberg (convención estándar)."""
    ct, st, ca, sa = np.cos(theta), np.sin(theta), np.cos(alpha), np.sin(alpha)
    return np.array([
        [ct, -st * ca, st * sa, a * ct],
        [st, ct * ca, -ct * sa, a * st],
        [0.0, sa, ca, d],
        [0.0, 0.0, 0.0, 1.0],
    ])


def directa(theta_h):
    """Cinemática directa: ángulo de volante [rad] -> desplazamiento de cremallera, ángulo de rueda y T_0^4."""
    x_r = RP * theta_h
    delta = np.arcsin(np.clip(x_r / LA, -1.0, 1.0))
    T = (dh(theta_h, D1, 0.0, ALPHA_C)
         @ dh(np.pi / 2, x_r, 0.0, np.pi / 2)
         @ dh(delta, 0.0, LB, 0.0)
         @ dh(0.0, 0.0, LA, 0.0))
    return x_r, delta, T


def inversa_volante(delta):
    """Cinemática inversa: ángulo de rueda [rad] -> ángulo de volante [rad]."""
    return (LA / RP) * np.sin(delta)


def ackermann(R):
    """Radio de giro R [m] (al centro del eje trasero) -> ángulos de rueda interior, exterior y de bicicleta."""
    d_i = np.arctan(L / (R - W / 2))
    d_o = np.arctan(L / (R + W / 2))
    d_b = np.arctan(L / R)
    return d_i, d_o, d_b


def main(out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    deg = np.degrees

    print(f"N = la/rp = {N:.1f}")
    print(f"Ángulo máximo de rueda: {deg(DELTA_MAX):.0f}°  ->  volante: {deg(inversa_volante(DELTA_MAX)):.0f}°")
    R_min = L / np.tan(DELTA_MAX) + W / 2
    print(f"Radio de giro mínimo (rueda interior a {deg(DELTA_MAX):.0f}°): {R_min:.2f} m")

    # Ejemplo numérico de la cadena DH
    th = np.radians(90.0)
    x_r, delta, T = directa(th)
    np.set_printoptions(precision=4, suppress=True)
    print(f"\nEjemplo: theta_h = 90°  ->  x_r = {x_r*1000:.2f} mm, delta = {deg(delta):.3f}° "
          f"(lineal theta_h/N = {deg(th/N):.3f}°)")
    print("T_0^4 =\n", T)

    # Verificación: inversa(directa(theta_h)) = theta_h
    ths = np.radians(np.linspace(-700, 700, 281))
    err = max(abs(inversa_volante(directa(t)[1]) - t) for t in ths)
    print(f"\nError máximo de ida y vuelta directa->inversa: {err:.2e} rad")

    # Error de la aproximación lineal delta = theta_h / N
    deltas = np.array([directa(t)[1] for t in ths])
    lin_err = deg(np.max(np.abs(deltas - ths / N)))
    print(f"Error máximo de la aproximación lineal en ±700° de volante: {lin_err:.2f}°")

    # Tabla de cinemática inversa para radios típicos
    print("\nR (m) | delta_i (°) | delta_o (°) | theta_h interior (°) | theta_h bicicleta (°)")
    rows = []
    for R in (5, 7.5, 10, 15, 20, 30, 50):
        d_i, d_o, d_b = ackermann(R)
        rows.append((R, deg(d_i), deg(d_o), deg(inversa_volante(d_i)), deg(inversa_volante(d_b))))
        print(f"{R:5.1f} | {deg(d_i):11.2f} | {deg(d_o):11.2f} | {deg(inversa_volante(d_i)):20.1f} | "
              f"{deg(inversa_volante(d_b)):20.1f}")
    np.savetxt(out / "inversa_tabla.csv", np.array(rows), delimiter=",", fmt="%.3f",
               header="R_m,delta_i_deg,delta_o_deg,theta_h_interior_deg,theta_h_bicicleta_deg", comments="")

    # Figura: (a) directa exacta vs lineal; (b) inversa con Ackermann
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(7.2, 3.0))
    th_deg = np.linspace(0, 700, 200)
    d_exact = [deg(directa(np.radians(t))[1]) for t in th_deg]
    a1.plot(th_deg, d_exact, color="#2a6fdb", lw=1.6, label="exacta (arcsen)")
    a1.plot(th_deg, th_deg / N, "--", color="#333333", lw=1, label=r"lineal $\theta_h/N$")
    a1.set_xlabel(r"Ángulo de volante $\theta_h$ (°)")
    a1.set_ylabel(r"Ángulo de rueda $\delta$ (°)")
    a1.set_title("(a) Directa", fontsize=9)
    a1.legend(frameon=False, fontsize=8)
    a1.grid(alpha=0.3)

    R = np.linspace(R_min + 0.05, 50, 400)
    d_i, d_o, d_b = ackermann(R)
    a2.plot(R, deg(inversa_volante(d_i)), color="#c2410c", lw=1.4, label="rueda interior")
    a2.plot(R, deg(inversa_volante(d_o)), color="#2a6fdb", lw=1.4, label="rueda exterior")
    a2.plot(R, deg(inversa_volante(d_b)), ":", color="#333333", lw=1.2, label="bicicleta")
    a2.set_xlabel("Radio de giro R (m)")
    a2.set_ylabel(r"Ángulo de volante $\theta_h$ (°)")
    a2.set_title("(b) Inversa (Ackermann)", fontsize=9)
    a2.set_ylim(0, 750)
    a2.legend(frameon=False, fontsize=8)
    a2.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(out / "cinematica.png", dpi=200)
    print(f"\nFigura y tabla guardadas en {out}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
