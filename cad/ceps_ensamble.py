"""
Pilar 1 (CAD) - Ensamble paramétrico de la columna de dirección asistida eléctrica (C-EPS).

Genera, con CadQuery, las 9 piezas de la lista de materiales con las mismas medidas que la
cinemática (cinematica/cinematica_direccion.py): rp = 7,5 mm, la = 0,15 m, lb = 0,30 m,
columna de 0,60 m inclinada 25°, vía de 1,58 m.

Salidas en <carpeta_salida>:
  - ceps_ensamble.step : ensamble completo (se abre en SolidWorks / FreeCAD / Fusion)
  - stl/<pieza>.stl    : una malla por pieza
  - bom.csv            : piezas, material, volumen y masa estimada

Uso:
    python ceps_ensamble.py <carpeta_salida>

Ejes: X lateral (derecha +), Y longitudinal (adelante +), Z vertical (arriba +). Unidades: mm.
"""
import csv
import math
import sys
from pathlib import Path

import cadquery as cq

# ---------------- Parámetros (mm), coherentes con la cinemática ----------------
RP = 7.5           # radio primitivo del piñón
LA = 150.0         # brazo de dirección (mangueta)
LB = 300.0         # bieleta
D1 = 600.0         # largo de columna (centro del volante -> extremo inferior)
ALPHA_C = 25.0     # inclinación de la columna respecto a la horizontal [°]
W = 1580.0         # vía delantera
X_PIN = -250.0     # posición lateral del piñón (conducción por la izquierda)
RACK_HALF = 400.0  # media longitud de la cremallera (extremo = rótula interior)
X_KP = RACK_HALF + LB          # eje de pivote de la mangueta = 700 mm
Y_AXLE = LA                    # eje de ruedas adelante de la cremallera
R_WHEEL, B_WHEEL = 330.0, 220.0

# Extremo inferior de la columna (sale del reductor) y dirección hacia el conductor
P1 = cq.Vector(-370.0, -450.0, 350.0)
U_COL = cq.Vector(0.0, -math.cos(math.radians(ALPHA_C)), math.sin(math.radians(ALPHA_C)))
P2 = P1 + U_COL * D1           # centro del volante

DENSIDAD = {  # kg/m^3
    "Acero AISI 1045": 7850, "Acero AISI 4140": 7850, "Acero de resorte": 7850,
    "Acero forjado": 7850, "Aluminio": 2700, "Fundición nodular": 7100,
    "Referencia": 0,  # ruedas: solo para ubicar el mecanismo, no forman parte del producto
}


def cyl(r, p_ini, p_fin):
    d = p_fin - p_ini
    return cq.Solid.makeCylinder(r, d.Length, p_ini, d.normalized())


def tubo(r_ext, r_int, p_ini, p_fin):
    return cyl(r_ext, p_ini, p_fin).cut(cyl(r_int, p_ini, p_fin))


def esfera(r, c):
    return cq.Solid.makeSphere(r).translate(c)


def engrane(r_primitivo, dientes, ancho, alto_diente):
    """Engrane recto simple: perfil de dientes trapezoidales extruido a lo largo de +Z."""
    pts = []
    paso = 2 * math.pi / dientes
    r_ext, r_raiz = r_primitivo + alto_diente / 2, r_primitivo - alto_diente / 2
    for i in range(dientes):
        a = i * paso
        for da, r in ((0.0, r_raiz), (0.2, r_ext), (0.45, r_ext), (0.65, r_raiz)):
            pts.append((r * math.cos(a + da * paso), r * math.sin(a + da * paso)))
    return cq.Workplane("XY").polyline(pts).close().extrude(ancho).val()


def volante():
    c = cq.Vector(0, 0, 0)
    aro = cq.Solid.makeTorus(190.0, 15.0)
    cubo = cq.Solid.makeCylinder(45.0, 40.0, cq.Vector(0, 0, -20))
    s = aro.fuse(cubo)
    for k in range(3):
        a = math.radians(-90 + 120 * k)
        s = s.fuse(cyl(9.0, c, cq.Vector(180 * math.cos(a), 180 * math.sin(a), 0)))
    # El eje del volante es Z local: se alinea con la columna y se lleva a P2
    eje = U_COL.cross(cq.Vector(0, 0, 1))
    ang = -math.degrees(math.acos(U_COL.z))
    return s.rotate(cq.Vector(0, 0, 0), eje, ang).translate(P2)


def piezas():
    out = {}
    # 1. Volante
    out["01_volante"] = (volante(), "Aluminio", (0.15, 0.15, 0.15))

    # 2. Eje superior de columna + camisa (de 230 mm sobre P1 hasta el volante)
    a, b = P1 + U_COL * 230, P2 - U_COL * 20
    eje = cyl(12.5, a, b).fuse(tubo(28.0, 24.0, a, b - U_COL * 60))
    out["02_eje_superior"] = (eje, "Acero AISI 1045", (0.55, 0.57, 0.6))

    # 3. Barra de torsión con sensor de torque (carcasa entre 170 y 230 mm)
    sen = tubo(32.0, 13.0, P1 + U_COL * 170, P1 + U_COL * 230).fuse(
        cyl(6.0, P1 + U_COL * 120, P1 + U_COL * 240))
    out["03_sensor_torsion"] = (sen, "Acero de resorte", (0.85, 0.65, 0.1))

    # 4. Motor EPS con reductor sinfín-corona (caja entre 40 y 165 mm; motor perpendicular)
    caja_c = P1 + U_COL * 100
    caja = cyl(55.0, P1 + U_COL * 40, P1 + U_COL * 165)
    lado = cq.Vector(1, 0, 0)
    motor = cyl(40.0, caja_c + lado * 40, caja_c + lado * 200)
    out["04_motor_reductor"] = (caja.fuse(motor), "Aluminio", (0.2, 0.35, 0.75))

    # 5. Eje intermedio con dos juntas universales
    p_pin_sup = cq.Vector(X_PIN, 0, 70.0)
    p_col_inf = P1 + U_COL * 40
    ji = cyl(10.0, p_pin_sup, p_col_inf)
    ji = ji.fuse(esfera(16.0, p_pin_sup)).fuse(esfera(16.0, p_col_inf))
    out["05_eje_intermedio"] = (ji, "Acero AISI 1045", (0.55, 0.57, 0.6))

    # 6. Piñón: 7 dientes, radio primitivo 7,5 mm, eje vertical sobre la cremallera
    pin = engrane(RP, 7, 30.0, 4.0).translate(cq.Vector(X_PIN, RP + 12.5, 10.0))
    pin = pin.fuse(cyl(6.0, cq.Vector(X_PIN, RP + 12.5, 40.0), p_pin_sup))
    out["06_pinon"] = (pin, "Acero AISI 4140", (0.8, 0.3, 0.2))

    # 7. Cremallera (barra Ø25 con zona dentada) y su carcasa
    x_a, x_b = cq.Vector(-RACK_HALF, 0, 25.0), cq.Vector(RACK_HALF, 0, 25.0)
    barra = cyl(12.5, x_a, x_b)
    dientes = None
    for i in range(14):
        x = X_PIN - 70 + i * 10
        d = cq.Solid.makeBox(4.0, 6.0, 25.0, cq.Vector(x, 9.0, 12.5))
        dientes = d if dientes is None else dientes.fuse(d)
    carcasa = tubo(24.0, 15.0, cq.Vector(-330, 0, 25.0), cq.Vector(330, 0, 25.0))
    out["07_cremallera_carcasa"] = (barra.fuse(dientes).fuse(carcasa), "Acero AISI 4140", (0.45, 0.45, 0.48))

    # 8. Bieletas: de la rótula interior (extremo de cremallera) al brazo de la mangueta
    bie = None
    for sgn in (-1, 1):
        p_in = cq.Vector(sgn * RACK_HALF, 0, 25.0)
        p_out = cq.Vector(sgn * X_KP, 0, 25.0)
        b = cyl(9.0, p_in, p_out).fuse(esfera(17.0, p_in)).fuse(esfera(15.0, p_out))
        bie = b if bie is None else bie.fuse(b)
    out["08_bieletas"] = (bie, "Acero forjado", (0.3, 0.3, 0.3))

    # 9. Manguetas (pivote + brazo de dirección la + mangueta) y 10. ruedas de referencia
    mang, rue = None, None
    for sgn in (-1, 1):
        kp = cq.Vector(sgn * X_KP, Y_AXLE, 0)
        pivote = cyl(30.0, kp - cq.Vector(0, 0, 110), kp + cq.Vector(0, 0, 110))
        brazo = cyl(14.0, kp + cq.Vector(0, 0, 25), cq.Vector(sgn * X_KP, 0, 25.0))
        punta = cyl(25.0, kp, cq.Vector(sgn * (W / 2 - B_WHEEL / 2), Y_AXLE, 0))
        m = pivote.fuse(brazo).fuse(punta)
        mang = m if mang is None else mang.fuse(m)
        c_rueda = cq.Vector(sgn * W / 2, Y_AXLE, 0)
        llanta = tubo(R_WHEEL, 200.0, c_rueda - cq.Vector(B_WHEEL / 2, 0, 0),
                      c_rueda + cq.Vector(B_WHEEL / 2, 0, 0))
        rin = cyl(200.0, c_rueda - cq.Vector(20, 0, 0), c_rueda + cq.Vector(20, 0, 0))
        r = llanta.fuse(rin)
        rue = r if rue is None else rue.fuse(r)
    out["09_manguetas"] = (mang, "Fundición nodular", (0.35, 0.3, 0.25))
    out["10_ruedas_referencia"] = (rue, "Referencia", (0.12, 0.12, 0.12))
    return out


def exportar_step_pieza(solido, ruta):
    """STEP de una pieza como un solo producto (multicuerpo si hace falta).

    Por defecto OpenCASCADE escribe un compuesto de varios sólidos como un
    mini-ensamble, y SolidWorks lo abre como subensamble; con
    write.step.assembly = 0 se escribe como una sola pieza.
    """
    from OCP.Interface import Interface_Static
    from OCP.STEPControl import STEPControl_Writer, STEPControl_AsIs

    Interface_Static.SetIVal_s("write.step.assembly", 0)
    Interface_Static.SetCVal_s("write.step.unit", "MM")
    Interface_Static.SetCVal_s("write.step.product.name", ruta.stem)
    w = STEPControl_Writer()
    w.Transfer(solido.wrapped, STEPControl_AsIs)
    w.Write(str(ruta))
    Interface_Static.SetIVal_s("write.step.assembly", 2)


def main(out_dir):
    out = Path(out_dir)
    (out / "stl").mkdir(parents=True, exist_ok=True)
    (out / "step_piezas").mkdir(parents=True, exist_ok=True)
    partes = piezas()
    assy = cq.Assembly(name="C-EPS")
    filas = []
    for nombre, (solido, material, color) in partes.items():
        assy.add(solido, name=nombre, color=cq.Color(*color))
        cq.exporters.export(cq.Workplane().add(solido), str(out / "stl" / f"{nombre}.stl"),
                            tolerance=0.8, angularTolerance=0.3)
        # Un STEP por pieza, en coordenadas globales: al insertarlas en un
        # ensamble de SolidWorks con su origen en el origen quedan en su sitio.
        exportar_step_pieza(solido, out / "step_piezas" / f"{nombre}.step")
        vol = solido.Volume() * 1e-9  # mm3 -> m3
        filas.append((nombre, material, vol * 1e6, vol * DENSIDAD[material]))
    assy.export(str(out / "ceps_ensamble.step"))
    # Ensamble como un solo cuerpo compuesto (sin árbol de ensamble).
    compuesto = cq.Compound.makeCompound([sol for sol, _, _ in partes.values()])
    cq.exporters.export(cq.Workplane().add(compuesto),
                        str(out / "ceps_ensamble_un_cuerpo.step"))
    with open(out / "bom.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["pieza", "material", "volumen_cm3", "masa_estimada_kg"])
        for f in filas:
            w.writerow([f[0], f[1], f"{f[2]:.1f}", f"{f[3]:.2f}"])
    for f in filas:
        print(f"{f[0]:24s} {f[1]:20s} {f[2]:10.1f} cm3 {f[3]:8.2f} kg")
    print(f"Centro del volante: ({P2.x:.0f}, {P2.y:.0f}, {P2.z:.0f}) mm")
    print(f"STEP y STL guardados en {out}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
