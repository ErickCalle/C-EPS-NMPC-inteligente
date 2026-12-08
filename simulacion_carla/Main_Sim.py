import os
import sys
import time
import glob
import ctypes
import numpy as np

# Configurar ruta opcional al API de CARLA si es necesario
try:
    sys.path.append(glob.glob('../carla/dist/carla-*%d.%d-%s.egg' % (
        sys.version_info.major,
        sys.version_info.minor,
        'win-amd64' if os.name == 'nt' else 'linux-x86_64'))[0])
except IndexError:
    pass

import carla

def main():
    # 1. Cargar la librería compartida del solver ACADO
    lib_path = os.path.abspath("libacado_solver.so")
    if not os.path.exists(lib_path):
        print(f"Error: No se encuentra la librería en {lib_path}")
        return

    libacado = ctypes.CDLL(lib_path)
    print("Librería ACADO cargada y enlazada correctamente.")

    # 2. Conexión con el servidor CARLA (Puerto 2000)
    client = carla.Client('localhost', 2000)
    client.set_timeout(10.0)
    
    world = client.get_world()
    print("Conectado exitosamente al mundo de CARLA.")

    # Configuración del mundo (modo asíncrono/síncrono)
    settings = world.get_settings()
    settings.synchronous_mode = False
    world.apply_settings(settings)

    # 3. Spawnear el vehículo (Lincoln MKZ)[cite: 1]
    blueprint_library = world.get_blueprint_library()
    vehicle_bp = blueprint_library.find('vehicle.lincoln.mkz_2017')
    
    # Obtener un punto de spawn inicial disponible
    spawn_points = world.get_map().get_spawn_points()
    spawn_point = spawn_points[0] if spawn_points else carla.Transform()

    vehicle = world.spawn_actor(vehicle_bp, spawn_point)
    print(f"Vehículo spawned exitosamente: {vehicle.type_id}")

    # Obtener el espectador de CARLA para posicionar la cámara detrás del auto
    spectator = world.get_spectator()

    print("--- Inicializando Solver ACADO NMPC para C-EPS ---")
    # Opcional: llamadas de inicialización del solver ACADO si las requiere tu cabecera
    # libacado.acado_initializeSolver()

    print("--- Entrando al Bucle RTI en Tiempo Real con CARLA ---")
    
    try:
        while True:
            # A. Obtener estado actual del vehículo desde CARLA
            transform = vehicle.get_transform()
            velocity = vehicle.get_velocity()
            
            v_x = velocity.x
            v_y = velocity.y
            yaw = np.radians(transform.rotation.yaw)
            
            # B. Actualizar la cámara del espectador para que siga al vehículo de forma fluida
            cam_transform = carla.Transform(
                transform.location + carla.Location(x=-6.0, z=3.0),
                carla.Rotation(pitch=-15.0, yaw=transform.rotation.yaw, roll=0.0)
            )
            spectator.set_transform(cam_transform)

            # C. Aquí se integrarán las llamadas al solver ACADO (ej. libacado.acado_solve())
            # y la extracción de variables de control optimizadas para el C-EPS.
            
            # D. Señales de control para la prueba de movimiento en CARLA
            throttle_cmd = 0.5 # Aceleración hacia adelante
            steering_cmd = 0.0  # Ángulo de dirección neutro
            
            # E. Aplicar el comando de control al vehículo
            carla_control = carla.VehicleControl(
                throttle=float(throttle_cmd),
                steer=float(steering_cmd),
                brake=0.0
            )
            vehicle.apply_control(carla_control)

            # Control de frecuencia del bucle (aprox. 100 Hz)
            time.sleep(0.01)

    except KeyboardInterrupt:
        print("\nSimulación interrumpida por el usuario. Limpiando actores...")
    finally:
        # Destruir el vehículo al salir para liberar el simulador
        vehicle.destroy()
        print("Vehículo destruido correctamente. ¡Hasta pronto!")

if __name__ == '__main__':
    main()