"""
Pilar 4 (Control) - Análisis de estabilidad del lazo NMPC de la C-EPS.

El modelo y los pesos se copian del código que generó ACADO
(acado_integrator.c: acado_rhs_forw; acado_solver.c: pesos W y WN, límite de Tm).

Método:
 1. Linealizar f(x, u) en el equilibrio x = 0, u = 0 (Th = 0, s = 0) para cada velocidad.
 2. Autovalores en lazo abierto.
 3. Cerca del equilibrio, con la restricción |Tm| <= 5 inactiva, una iteración RTI equivale a un
    MPC lineal sin restricciones. Su ley es u = -K x, con K el primer paso de la recursión de Riccati
    de horizonte finito (20 pasos, Ts = 0,02 s, peso terminal QN). Se calculan los autovalores
    de A_d - B_d K, también con la ganancia de asistencia k_assist(vx) aplicada a la salida.

Uso:
    python estabilidad_nmpc.py <carpeta_salida>
"""
import sys
from pathlib import Path

import numpy as np
from scipy.linalg import expm
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

TS, HP = 0.02, 20
Q = np.diag([100.0, 50.0, 10.0])   # pesos sobre beta, gamma, theta_h
R = np.array([[1.0]])              # peso sobre Tm
QN = np.diag([200.0, 100.0, 20.0])  # peso terminal
C = np.zeros((3, 6))
C[0, 0] = C[1, 1] = C[2, 2] = 1.0   # salidas reguladas: beta, gamma, theta_h
VELOCIDADES = [5.0, 10.0, 20.0, 28.0]


def f(x, u, vx, th=0.0, s=0.0):
    """Modelo exacto del solver ACADO (acado_rhs_forw)."""
    beta, gamma, theta_h, w_h, theta_m, w_m = x
    v = vx + 0.1
    a_f = theta_m / 20.0 - beta - 1.2 * gamma / v
    a_r = -beta + 1.6 * gamma / v
    Fyf = np.sin(1.3 * np.arctan(10.0 * a_f)) + s
    Fyr = np.sin(1.3 * np.arctan(10.0 * a_r)) + s
    c = np.cos(theta_m / 20.0)
    return np.array([
        (Fyf * c + Fyr) / (1500.0 * v) - gamma,
        4e-4 * (1.2 * Fyf * c - 1.6 * Fyr),
        w_h,
        5.0 * (th - 0.1 * w_h - 120.0 * (theta_h - theta_m)),
        w_m,
        20.0 * (u - 0.2 * w_m - 120.0 * (theta_m - theta_h) - 0.5 * np.tan(theta_m / 0.31833333) - 0.05 * Fyf),
    ])


def linealizar(vx, eps=1e-6):
    x0, u0 = np.zeros(6), 0.0
    A = np.zeros((6, 6))
    for i in range(6):
        dx = np.zeros(6)
        dx[i] = eps
        A[:, i] = (f(x0 + dx, u0, vx) - f(x0 - dx, u0, vx)) / (2 * eps)
    B = ((f(x0, u0 + eps, vx) - f(x0, u0 - eps, vx)) / (2 * eps)).reshape(6, 1)
    return A, B


def discretizar(A, B):
    M = np.zeros((7, 7))
    M[:6, :6], M[:6, 6:] = A, B
    E = expm(M * TS)
    return E[:6, :6], E[:6, 6:]


def ganancia_mpc(Ad, Bd):
    """Primer paso de la recursión de Riccati de horizonte finito = ley del MPC lineal sin restricciones."""
    Qx, P = C.T @ Q @ C, C.T @ QN @ C
    K = None
    for _ in range(HP):
        K = np.linalg.solve(R + Bd.T @ P @ Bd, Bd.T @ P @ Ad)
        P = Qx + Ad.T @ P @ (Ad - Bd @ K)
    return K


def k_assist(vx):
    return float(np.clip(1.0 - 0.70 * vx / 28.0, 0.30, 1.0))


def main(out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    rows, polos = [], {}
    print("vx | k_assist | Re máx. LA (1/s) | rho LC NMPC | rho LC con k_assist | Re máx. LC equiv. (1/s)")
    for vx in VELOCIDADES:
        A, B = linealizar(vx)
        Ad, Bd = discretizar(A, B)
        K = ganancia_mpc(Ad, Bd)
        k = k_assist(vx)
        lam_la = np.linalg.eigvals(A)
        lam_lc = np.linalg.eigvals(Ad - Bd @ K)
        lam_lck = np.linalg.eigvals(Ad - k * Bd @ K)
        rho, rho_k = np.max(np.abs(lam_lc)), np.max(np.abs(lam_lck))
        s_lc = np.log(lam_lck.astype(complex)) / TS  # equivalente en tiempo continuo
        rows.append([vx, k, np.max(lam_la.real), rho, rho_k, np.max(s_lc.real)])
        polos[vx] = (lam_la, lam_lck)
        print(f"{vx:4.0f} | {k:8.2f} | {np.max(lam_la.real):16.4f} | {rho:11.5f} | {rho_k:19.5f} | "
              f"{np.max(s_lc.real):23.4f}")
        np.set_printoptions(precision=4, suppress=True)
        print("     autovalores LA:", np.sort_complex(lam_la))
        print("     K =", K.ravel())

    np.savetxt(out / "estabilidad.csv", np.array(rows), delimiter=",", fmt="%.5f",
               header="vx_mps,k_assist,re_max_lazo_abierto,rho_lazo_cerrado,rho_lazo_cerrado_kassist,"
                      "re_max_lazo_cerrado_equiv", comments="")

    # Modos en tiempo continuo equivalente, con su amortiguamiento, por velocidad
    print("\nModos (polo con parte imaginaria positiva, amortiguamiento zeta):")
    grupos = (("lateral", 0.0, 0.5), ("columna", 0.5, 20.0), ("motor", 20.0, 1e9))
    modos = []
    for vx in VELOCIDADES:
        la, lck = polos[vx]
        lc = np.log(lck.astype(complex)) / TS
        for nombre, lo, hi in grupos:
            pa = [z for z in la if lo <= z.imag < hi][0]
            pc = [z for z in lc if lo <= z.imag < hi][0]
            za, zc = -pa.real / abs(pa), -pc.real / abs(pc)
            modos.append((vx, nombre, pa.real, pa.imag, za, pc.real, pc.imag, zc))
            print(f"  {vx:4.0f} m/s {nombre:8s} LA {pa.real:+.4f}+{pa.imag:.3f}j (zeta {za:.3f})  "
                  f"LC {pc.real:+.4f}+{pc.imag:.3f}j (zeta {zc:.3f})")
    with open(out / "modos.csv", "w", encoding="utf-8") as fh:
        fh.write("vx_mps,modo,re_LA,im_LA,zeta_LA,re_LC,im_LC,zeta_LC\n")
        for r in modos:
            fh.write(f"{r[0]:.0f},{r[1]}," + ",".join(f"{v:.4f}" for v in r[2:]) + "\n")

    # Figura: modo de la columna, lazo abierto (x) frente a lazo cerrado con k_assist (o)
    fig, ax = plt.subplots(figsize=(4.6, 3.2))
    colores = ["#2a6fdb", "#0f9d58", "#c2410c", "#7c3aed"]
    col = [z for z in polos[VELOCIDADES[0]][0] if 0.5 <= abs(z.imag) < 20]
    ax.scatter([z.real for z in col], [z.imag for z in col], marker="x", s=40, color="#333333",
               label="lazo abierto")
    for c, vx in zip(colores, VELOCIDADES):
        lc = np.log(polos[vx][1].astype(complex)) / TS
        pts = [z for z in lc if 0.5 <= abs(z.imag) < 20]
        ax.scatter([z.real for z in pts], [z.imag for z in pts], s=22, color=c,
                   label=f"lazo cerrado, {vx:.0f} m/s")
    ax.axvline(0, color="#333333", lw=0.8)
    ax.set_xlim(-1.6, 0.1)
    ax.set_xlabel("Re (1/s)")
    ax.set_ylabel("Im (1/s)")
    ax.set_title("Modo de la columna (volante-motor)", fontsize=9)
    ax.legend(frameon=False, fontsize=7, loc="center left")
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(out / "polos.png", dpi=200)
    print(f"\nResultados en {out}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
