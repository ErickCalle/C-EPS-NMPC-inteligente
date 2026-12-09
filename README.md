# C-EPS inteligente con NMPC: archivos de entrega

MEC-650 Mecatrónica II (UMSA), proyecto final.
## Autores

| | Integrante | GitHub |
|---|---|---|
| <img src="https://github.com/ErickCalle.png" width="48"> | Cristian Erick Calle Ali | [@ErickCalle](https://github.com/ErickCalle) |
| <img src="https://github.com/CrisProjects2025.png" width="48"> | Eloy Cristian Sarabia Yapuchura | [@CrisProjects2025](https://github.com/CrisProjects2025) |
| <img src="https://github.com/borisivanma.png" width="48"> | Boris Ivan Machaca Tancara | [@borisivanma](https://github.com/borisivanma) |

Repositorio: https://github.com/ErickCalle/C-EPS-NMPC-inteligente

Video de la simulación en CARLA: https://youtu.be/19JkjBH2g4o

## Contenido

| Carpeta | Pilar | Contenido |
|---|---|---|
| `articulo/` | — | `articulo.pdf` (artículo final), `articulo.tex` (fuente LaTeX, IEEEtran) y `figs/` |
| `cad/` | CAD | `ceps_ensamble.py` (modelo paramétrico en CadQuery), `vistas_cad.py` (vistas ortográficas); `resultados/ceps_ensamble.step` (ensamble con árbol de piezas), `resultados/ceps_ensamble_un_cuerpo.step` (todo el ensamble como un solo cuerpo), `resultados/step_piezas/` (un STEP y un SLDPRT por pieza, en coordenadas globales, y el ensamble `C-EPS_ensamble.SLDASM`), `armar_ensamble_solidworks.py` (arma el ensamble en SolidWorks), `resultados/stl/` (una pieza por archivo), `resultados/bom.csv` (lista de piezas, materiales y masas) |
| `cinematica/` | Cinemática | `cinematica_direccion.py` (DH directa, inversa analítica y Ackermann); `resultados/` (figura, tabla de inversa y salida de consola) |
| `ml/` | Machine Learning | `ml_tm_regresion.py` (regresión del torque de asistencia: Random Forest, MLP y lineal); `resultados/` (métricas, importancia de variables y figuras); `resultados_ar/` (variante autorregresiva, descartada en el artículo frente a la línea base de persistencia) |
| `control/` | Control | `estabilidad_nmpc.py` (linealización, discretización, ganancia MPC equivalente y polos); `fig_resultados_carla.py` (figura de resultados en CARLA); `resultados/` |
| `simulacion_carla/` | Control | Simulación NMPC en CARLA: `Main_Sim2.py` (lazo RTI con perfiles PERF_1 a PERF_4), solver C generado con ACADO Toolkit, qpOASES, `libacado_solver.so` (Linux) y los registros `nmpc_ceps_log_1..3.csv` usados por el ML y por las figuras |

## Abrir el CAD en SolidWorks

- **Ensamble nativo:** abrir `cad/resultados/step_piezas/C-EPS_ensamble.SLDASM` (SolidWorks 2022 o posterior). Usa las 10 piezas `.SLDPRT` de la misma carpeta, cada una en su posición; mantener todos esos archivos juntos.
- **Sin SolidWorks 2022:** abrir `cad/resultados/ceps_ensamble_un_cuerpo.step` o los STEP de `cad/resultados/step_piezas/`. Para regenerar el ensamble nativo: `python cad/armar_ensamble_solidworks.py cad/resultados/step_piezas` (requiere SolidWorks y `pywin32`).
- El modelo usa Z hacia arriba; en SolidWorks la vista isométrica lo muestra inclinado. Los STL son mallas para vista e impresión 3D, no sólidos.

## Cómo reproducir los resultados

Requiere Python 3.10 o superior:

```
pip install -r requirements.txt
```

Desde esta carpeta (`MEC650_entrega`):

```
python cad/ceps_ensamble.py cad/resultados
python cad/vistas_cad.py cad/resultados/stl cad/resultados/vistas_cad.png
python cinematica/cinematica_direccion.py cinematica/resultados
python control/estabilidad_nmpc.py control/resultados
python control/fig_resultados_carla.py simulacion_carla/nmpc_ceps_log_3.csv articulo/figs/resultados_carla.png
python ml/ml_tm_regresion.py simulacion_carla ml/resultados
```

Los scripts de CAD, cinemática, estabilidad y ML no necesitan CARLA: el ML y la figura de resultados leen los registros CSV ya grabados.

### Simulación en CARLA (opcional)

Requiere Linux, el simulador CARLA en ejecución (`localhost:2000`), su API de Python y `pygame`:

```
cd simulacion_carla
make            # recompila libacado_solver.so si hace falta
python Main_Sim2.py
```

Cada ejecución crea un nuevo `nmpc_ceps_log_<k>.csv`.

## Origen

El controlador NMPC, el solver y los registros de CARLA provienen de la tesis de maestría de E. C. Sarabia Yapuchura (UPEA, 2026), citada como [1] en el artículo. El CAD, la cinemática, el modelo de ML y el análisis de estabilidad se desarrollaron para este proyecto.
