import time
import logging
import threading
from datetime import datetime, timezone, timedelta

from src.core.config import get_simulation_interval
from src.epanet.simulator import simulate_all

logger = logging.getLogger(__name__)

class SimulationScheduler:
    def __init__(self):
        self.simulation_interval = get_simulation_interval()
        self.simulation_thread = None
        self.stop_event = threading.Event()

    def run_simulation(self):
        """Ejecuta una simulacion para todos los municipios"""
        try:
            logger.info("=" * 60)
            logger.info("INICIANDO SIMULACION")
            logger.info("=" * 60)

            results = simulate_all(duration_hours=24, test_mode=False)

            logger.info("=" * 60)
            logger.info("RESULTADOS DE SIMULACION")
            logger.info("=" * 60)

            for r in results:
                if r.get('success'):
                    logger.info(
                        f"{r['municipio']}: {r['nodos']} nodos, "
                        f"{r['registros']} registros, {r['tiempo_segundos']}s"
                    )
                else:
                    logger.error(f"{r['municipio']}: {r.get('error')}")

        except Exception as e:
            logger.error(f"Error en simulacion: {e}")

    def simulation_loop(self):
        """Bucle de simulacion que corre cada hora"""
        logger.info(f"Scheduler iniciado - intervalo: {self.simulation_interval} hora(s)")

        while not self.stop_event.is_set():
            try:
                self.run_simulation()

                # Dormir hasta la proxima simulacion
                now = datetime.now(timezone.utc)
                next_hour = now.replace(minute=0, second=0, microsecond=0)
                next_hour += timedelta(hours=self.simulation_interval)  # FIX: era timezone() en lugar de timedelta()

                sleep_seconds = (next_hour - now).total_seconds()
                logger.info(f"Proxima simulacion en {sleep_seconds/3600:.1f} horas")

                for _ in range(int(sleep_seconds)):
                    if self.stop_event.is_set():
                        break
                    time.sleep(1)

            except Exception as e:
                logger.error(f"Error en bucle de simulacion: {e}")
                time.sleep(60)

        logger.info("Scheduler detenido")

    def start(self):
        """Inicia el scheduler en un hilo separado"""
        if self.simulation_thread and self.simulation_thread.is_alive():
            logger.warning("Scheduler ya esta corriendo")
            return

        self.stop_event.clear()
        self.simulation_thread = threading.Thread(
            target=self.simulation_loop,
            daemon=True,
            name="SimulationScheduler"
        )
        self.simulation_thread.start()
        logger.info("Scheduler iniciado en segundo plano")

    def stop(self):
        """Detiene el scheduler de simulaciones"""
        if self.simulation_thread and self.simulation_thread.is_alive():
            logger.info("Deteniendo scheduler...")
            self.stop_event.set()
            self.simulation_thread.join(timeout=10)
            logger.info("Scheduler detenido")

    def is_running(self) -> bool:
        return self.simulation_thread is not None and self.simulation_thread.is_alive()
