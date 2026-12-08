"""Arma el ensamble C-EPS en SolidWorks a partir de los STEP por pieza.

Uso (Windows con SolidWorks instalado y pywin32):
    python armar_ensamble_solidworks.py resultados/step_piezas

1. Importa cada <pieza>.step y la guarda como <pieza>.SLDPRT en la misma carpeta.
2. Crea un ensamble nuevo, inserta las 10 piezas con su origen en el origen
   del ensamble (todas están en coordenadas globales, así que quedan en su
   sitio) y lo guarda como C-EPS_ensamble.SLDASM.
"""
import sys
from pathlib import Path

import pythoncom
import win32com.client
from win32com.client import VARIANT


def ref_int():
    return VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)


def main(carpeta):
    d = Path(carpeta).resolve()
    sw = win32com.client.Dispatch("SldWorks.Application")
    sw.Visible = True

    partes = []
    for f in sorted(d.glob("*.step")):
        doc = sw.LoadFile4(str(f), "r", sw.GetImportFileData(str(f)), ref_int())
        if doc is None or doc.GetType != 1:
            sys.exit(f"No se pudo importar {f.name} como pieza")
        dest = d / (f.stem + ".SLDPRT")
        doc.SaveAs3(str(dest), 0, 1)
        sw.CloseDoc(doc.GetTitle)
        partes.append(dest)
        print("pieza", dest.name)

    asm = sw.NewDocument(sw.GetUserPreferenceStringValue(9), 0, 0, 0)
    titulo = asm.GetTitle
    for p in partes:
        pd = sw.OpenDoc6(str(p), 1, 1, "", ref_int(), ref_int())
        caja = pd.GetPartBox(True)
        c = [(caja[i] + caja[i + 3]) / 2 for i in range(3)]
        sw.ActivateDoc3(titulo, False, 0, ref_int())
        asm = sw.ActiveDoc
        # AddComponent5 recibe el centro de la caja: así el origen de la
        # pieza coincide con el del ensamble.
        comp = asm.AddComponent5(str(p), 0, "", False, "", c[0], c[1], c[2])
        t = list(comp.Transform2.ArrayData)
        print(f"{comp.Name2:28s} traslación mm = {[round(x * 1000, 3) for x in t[9:12]]}")
        sw.CloseDoc(p.name)

    asm = sw.ActiveDoc
    asm.ForceRebuild3(False)
    asm.ShowNamedView2("*Isometric", 7)
    asm.ViewZoomtofit2()
    out = d / "C-EPS_ensamble.SLDASM"
    asm.SaveAs3(str(out), 0, 1)
    print("ensamble guardado en", out)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
