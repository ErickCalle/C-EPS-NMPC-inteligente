import os
import re
import sys
import time
import glob
import csv
import ctypes
import numpy as np

# Configurar ruta opcional al API de CARLA
try:
    sys.path.append(glob.glob('../carla/dist/carla-*%d.%d-%s.egg' % (
        sys.version_info.major,
        sys.version_info.minor,
        'win-amd64' if os.name == 'nt' else 'linux-x86_64'))[0])
except IndexError:
    pass

import carla

try:
    import pygame
except ImportError:
    raise RuntimeError("Se requiere 'pygame'. Instálalo con: pip install pygame")

# --- DIMENSIONES SEGÚN acado_common.h ---
NX  = 6     # [beta, gamma, theta_h, dtheta_h, theta_m, dtheta_m]
NU  = 1     # [Tm]
NOD = 3     # [s_slip, Th, vx_od]
NY  = 4     # [beta, gamma, theta_h, Tm]
NYN = 3     # [beta, gamma, theta_h]
N   = 20    # Intervalos del horizonte (0.4 s a Ts = 0.02 s)
DT  = 0.02  # 50 Hz


class ACADOvariables(ctypes.Structure):
    _fields_ = [
        ("dummy", ctypes.c_int),
        ("x",     ctypes.c_double * (NX * (N + 1))),
        ("u",     ctypes.c_double * (NU * N)),
        ("od",    ctypes.c_double * (NOD * (N + 1))),
        ("y",     ctypes.c_double * (NY * N)),
        ("yN",    ctypes.c_double * NYN),
        ("x0",    ctypes.c_double * NX),
    ]


def clamp(val, lo, hi):
    return max(lo, min(hi, val))


def is_valid_row(values):
    for v in values:
        if isinstance(v, float) and (np.isnan(v) or np.isinf(v)):
            return False
    return True


def smooth_rate_limited(target, prev, alpha=0.25, max_step=0.40, lo=-5.0, hi=5.0):
    blended = alpha * target + (1.0 - alpha) * prev
    step = clamp(blended - prev, -max_step, max_step)
    return float(clamp(prev + step, lo, hi))


def get_next_log_path(directory, prefix="nmpc_ceps_log_", ext=".csv"):
    """Genera la ruta nmpc_ceps_log_<k>.csv con el siguiente índice disponible."""
    pattern = re.compile(rf"^{re.escape(prefix)}(\d+){re.escape(ext)}$")
    max_idx = 0
    for fname in os.listdir(directory):
        match = pattern.match(fname)
        if match:
            idx = int(match.group(1))
            if idx > max_idx:
                max_idx = idx
    return os.path.abspath(os.path.join(directory, f"{prefix}{max_idx + 1}{ext}"))


def main():
    pygame.init()
    screen = pygame.display.set_mode((660, 310))
    pygame.display.set_caption("CARLA - NMPC C-EPS (50 Hz, NOD=3 vx_od) | HAZ CLIC AQUÍ")
    font = pygame.font.SysFont("Arial", 16)

    # 1. Cargar librería compartida ACADO
    lib_path = os.path.abspath("libacado_solver.so")
    if not os.path.exists(lib_path):
        print(f"Error: No se encuentra {lib_path}")
        return

    libacado = ctypes.CDLL(lib_path)
    print("Librería ACADO cargada y enlazada correctamente.")

    try:
        acado_vars = ACADOvariables.in_dll(libacado, "acadoVariables")
        print("Estructura acadoVariables enlazada con éxito (NOD=3).")
    except Exception as e:
        print(f"Error al enlazar acadoVariables: {e}")
        return

    libacado.acado_initializeSolver()
    try:
        libacado.acado_preparationStep()
    except Exception:
        pass

    # 2. Conexión con CARLA
    client = carla.Client('localhost', 2000)
    client.set_timeout(10.0)
    world = client.get_world()
    print("Conectado exitosamente al mundo de CARLA.")

    settings = world.get_settings()
    settings.synchronous_mode = False
    world.apply_settings(settings)

    # 3. Spawnear Lincoln MKZ
    blueprint_library = world.get_blueprint_library()
    vehicle_bp = blueprint_library.find('vehicle.lincoln.mkz_2017')
    spawn_points = world.get_map().get_spawn_points()
    spawn_point = spawn_points[0] if spawn_points else carla.Transform()

    vehicle = world.spawn_actor(vehicle_bp, spawn_point)
    vehicle.set_autopilot(False)
    print(f"Vehículo spawned exitosamente: {vehicle.type_id}")
    spectator = world.get_spectator()

    # Logger CSV incremental: nmpc_ceps_log_1.csv, nmpc_ceps_log_2.csv, ...
    script_dir = os.path.dirname(os.path.abspath(__file__))
    log_path = get_next_log_path(script_dir, prefix="nmpc_ceps_log_", ext=".csv")
    log_file = open(log_path, mode="w", newline="")
    writer = csv.writer(log_file)
    writer.writerow([
        "t_s", "profile", "vx_mps", "vx_solver", "k_assist", "yaw_rate",
        "theta_h", "dtheta_h", "theta_m", "Th_Nm",
        "raw_Tm", "Tm_u0", "steer_cmd", "steer_applied", "status"
    ])
    print(f"Registrando telemetría en: {log_path}")

    throttle_val = 0.0
    steer_cmd = 0.0
    steer_smoothed = 0.0
    brake_val = 0.0
    reverse_bool = False
    target_speed_mps = None
    profile_name = "MANUAL"

    prev_theta_h = 0.0
    dtheta_h_filt = 0.0
    theta_m = 0.0
    dtheta_m = 0.0
    raw_Tm_filt = 0.0
    optimal_Tm = 0.0
    status = 0
    t0 = time.time()

    print("--- Entrando al Bucle NMPC C-EPS en Tiempo Real (50 Hz, NOD=3) ---")
    print("IMPORTANTE: Mantén clicada la ventana de Pygame para leer teclas.")
    print("Controles: [W] Adel | [S] Atrás | [X] Freno | [A][D] Giro | [1..4] Perfiles vel | [0] Manual | [Q] Salir")

    try:
        running = True
        while running:
            loop_start = time.time()
            t_now = loop_start - t0

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False

            keys = pygame.key.get_pressed()
            if keys[pygame.K_ESCAPE] or keys[pygame.K_q]:
                break

            # Selección de perfiles de velocidad
            if keys[pygame.K_0]:
                target_speed_mps = None
                profile_name = "MANUAL"
            elif keys[pygame.K_1]:
                target_speed_mps = 5.0
                profile_name = "PERF_1 (5 m/s)"
            elif keys[pygame.K_2]:
                target_speed_mps = 10.0
                profile_name = "PERF_2 (10 m/s)"
            elif keys[pygame.K_3]:
                target_speed_mps = 20.0
                profile_name = "PERF_3 (20 m/s)"
            elif keys[pygame.K_4]:
                target_speed_mps = 28.0
                profile_name = "PERF_4 (28 m/s)"

            # Estados en CARLA
            transform = vehicle.get_transform()
            velocity = vehicle.get_velocity()
            angular_vel = vehicle.get_angular_velocity()
            control = vehicle.get_control()

            yaw_rad = np.radians(transform.rotation.yaw)
            v_x = float(velocity.x * np.cos(yaw_rad) + velocity.y * np.sin(yaw_rad))
            vx_solver = float(clamp(v_x, 0.5, 40.0))
            yaw_rate = float(clamp(angular_vel.z, -3.5, 3.5))

            # Control longitudinal: perfil de velocidad o manual directo
            throttle_val = 0.0
            brake_val = 0.0
            reverse_bool = False

            if target_speed_mps is not None:
                err_v = target_speed_mps - v_x
                if err_v >= 0.0:
                    throttle_val = clamp(0.15 * err_v, 0.0, 0.85)
                    brake_val = 0.0
                else:
                    throttle_val = 0.0
                    brake_val = clamp(-0.20 * err_v, 0.0, 0.8)
            else:
                if keys[pygame.K_w] or keys[pygame.K_UP]:
                    throttle_val = 0.6
                elif keys[pygame.K_s] or keys[pygame.K_DOWN]:
                    throttle_val = 0.5
                    reverse_bool = True
                elif keys[pygame.K_x]:
                    brake_val = 1.0

            # Control lateral directo + suavizado ligero
            if keys[pygame.K_a] or keys[pygame.K_LEFT]:
                steer_cmd = -0.65
            elif keys[pygame.K_d] or keys[pygame.K_RIGHT]:
                steer_cmd = 0.65
            else:
                steer_cmd = 0.0

            steer_smoothed = float(0.50 * steer_cmd + 0.50 * steer_smoothed)

            # Ángulo de volante y derivada filtrada
            theta_h = float(clamp(control.steer * 1.22, -1.22, 1.22))
            raw_dtheta_h = (theta_h - prev_theta_h) / DT
            prev_theta_h = theta_h
            dtheta_h_filt = float(clamp(0.25 * raw_dtheta_h + 0.75 * dtheta_h_filt, -3.0, 3.0))

            # Integración suave del eje del motor en misma escala angular que theta_h
            ddtheta_m = float(clamp(0.4 * optimal_Tm - 1.5 * dtheta_m - 2.0 * (theta_m - theta_h), -25.0, 25.0))
            dtheta_m = float(clamp(dtheta_m + ddtheta_m * DT, -5.0, 5.0))
            theta_m = float(clamp(theta_m + dtheta_m * DT, -1.5, 1.5))

            # Ganancia de asistencia decreciente con la velocidad
            vx_pos = max(0.0, v_x)
            k_assist = float(clamp(1.0 - 0.70 * (vx_pos / 28.0), 0.30, 1.0))

            # Torque manual del conductor [N*m] y s_slip [N]
            Th_driver = float(clamp(-steer_smoothed * 0.8, -1.0, 1.0))
            s_slip_val = 0.0
            theta_h_ref = float(clamp(steer_cmd * 1.22, -1.22, 1.22))

            state_vec = [0.0, yaw_rate, theta_h, dtheta_h_filt, theta_m, dtheta_m]

            for i in range(NX):
                acado_vars.x0[i] = state_vec[i]
                acado_vars.x[i] = state_vec[i]

            for k in range(N + 1):
                acado_vars.od[NOD * k + 0] = s_slip_val
                acado_vars.od[NOD * k + 1] = Th_driver
                acado_vars.od[NOD * k + 2] = vx_solver

            for k in range(N):
                acado_vars.y[NY * k + 0] = 0.0
                acado_vars.y[NY * k + 1] = 0.0
                acado_vars.y[NY * k + 2] = theta_h_ref
                acado_vars.y[NY * k + 3] = 0.0

            acado_vars.yN[0] = 0.0
            acado_vars.yN[1] = 0.0
            acado_vars.yN[2] = theta_h_ref

            try:
                status = libacado.acado_feedbackStep()
                libacado.acado_preparationStep()
            except Exception:
                try:
                    status = libacado.acado_solve()
                except Exception:
                    status = -1

            raw_Tm_inst = float(clamp(acado_vars.u[0], -5.0, 5.0))
            raw_Tm_filt = smooth_rate_limited(
                raw_Tm_inst, raw_Tm_filt, alpha=0.25, max_step=0.40, lo=-5.0, hi=5.0
            )
            optimal_Tm = float(clamp(raw_Tm_filt * k_assist, -5.0, 5.0))

            # Aporte acotado de asistencia sobre la dirección
            steer_applied = float(clamp(steer_smoothed + 0.03 * optimal_Tm, -1.0, 1.0))

            vehicle.apply_control(carla.VehicleControl(
                throttle=float(throttle_val),
                steer=steer_applied,
                brake=float(brake_val),
                hand_brake=False,
                reverse=reverse_bool
            ))

            # Cámara centrada detrás del vehículo
            cam_location = transform.transform(carla.Location(x=-6.0, z=3.0))
            cam_rotation = carla.Rotation(pitch=-15.0, yaw=transform.rotation.yaw, roll=0.0)
            spectator.set_transform(carla.Transform(cam_location, cam_rotation))

            # Telemetría Pygame
            screen.fill((30, 30, 30))
            speed_kmh = np.sqrt(velocity.x**2 + velocity.y**2) * 3.6
            texts = [
                "--- NMPC C-EPS (50 Hz, NOD=3 vx_od) | TORQUE FILTRADO + PERFILES ---",
                f"Perfil: {profile_name} | v_x: {v_x:.2f} m/s (od: {vx_solver:.2f}) | k_assist: {k_assist:.2f}",
                f"thr: {throttle_val:.2f} | brk: {brake_val:.2f} | str_app: {steer_applied:+.2f} | st: {status}",
                f"Torque Asistencia C-EPS u[0]: {optimal_Tm:+.4f} Nm (raw_filt: {raw_Tm_filt:+.4f})",
                f"theta_h: {np.degrees(theta_h):+.1f} deg | Th: {Th_driver:+.2f} Nm | km/h: {speed_kmh:.1f}",
                "Teclas [W/S/X/A/D] | [1..4] Perfiles | [0] Manual | [Q] Salir"
            ]
            for i, txt in enumerate(texts):
                color = (0, 255, 128) if i == 0 else (255, 255, 255)
                screen.blit(font.render(txt, True, color), (15, 10 + i * 44))
            pygame.display.flip()

            u_horizon = [round(float(acado_vars.u[i]) * k_assist, 4) for i in range(min(5, N))]
            print(
                f"[{profile_name}] v_x={v_x:5.2f} (od={vx_solver:5.2f}) | thr={throttle_val:.2f} brk={brake_val:.2f} "
                f"str={steer_applied:+.2f} | k={k_assist:.2f} | u_asist[0..4]={u_horizon}"
            )

            row_data = [
                round(t_now, 3), profile_name, round(v_x, 4), round(vx_solver, 4),
                round(k_assist, 4), round(yaw_rate, 4), round(theta_h, 4),
                round(dtheta_h_filt, 4), round(theta_m, 4), round(Th_driver, 4),
                round(raw_Tm_filt, 5), round(optimal_Tm, 5), round(steer_cmd, 4),
                round(steer_applied, 4), int(status)
            ]
            if status == 0 and is_valid_row(row_data):
                writer.writerow(row_data)

            elapsed = time.time() - loop_start
            if elapsed < DT:
                time.sleep(DT - elapsed)

    except KeyboardInterrupt:
        print("\nSimulación interrumpida.")
    finally:
        log_file.close()
        pygame.quit()
        vehicle.destroy()
        print(f"Log guardado en: {log_path}")
        print("Vehículo destruido correctamente.")


if __name__ == '__main__':
    main()