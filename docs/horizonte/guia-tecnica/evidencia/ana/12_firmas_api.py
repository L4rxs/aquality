"""Spike ANA: firmas reales (inspect.signature) de las funciones de statsforecast, mlforecast,
utilsforecast y wntr que cita la guía."""
import inspect, sys, warnings
from importlib.metadata import version
warnings.simplefilter("ignore")
print("fecha: 2026-12-12"); print("comando: python -W ignore 12_firmas_api.py"); print("python:", sys.version.split()[0])
for p in ("statsforecast", "mlforecast", "utilsforecast", "wntr", "scipy"):
    print(f"  {p}=={version(p)}")
from utilsforecast import losses, evaluation
print("utilsforecast.losses:", [n for n in dir(losses) if not n[0].isupper() and not n.startswith("_") and n not in ("np",)])
for n in ("mae", "smape", "mase", "wape"):
    print(f"losses.{n}{inspect.signature(getattr(losses, n))}")
print(f"evaluation.evaluate{inspect.signature(evaluation.evaluate)}")
from statsforecast import StatsForecast
from statsforecast.models import MSTL, AutoETS, SeasonalNaive
print(f"StatsForecast{inspect.signature(StatsForecast.__init__)}")
print(f"StatsForecast.forecast{inspect.signature(StatsForecast.forecast)}")
print(f"StatsForecast.cross_validation{inspect.signature(StatsForecast.cross_validation)}")
print(f"MSTL{inspect.signature(MSTL.__init__)}")
print(f"AutoETS{inspect.signature(AutoETS.__init__)}")
print(f"SeasonalNaive{inspect.signature(SeasonalNaive.__init__)}")
from mlforecast import MLForecast
print(f"MLForecast{inspect.signature(MLForecast.__init__)}")
print(f"MLForecast.fit{inspect.signature(MLForecast.fit)}")
print(f"MLForecast.predict{inspect.signature(MLForecast.predict)}")
print(f"MLForecast.cross_validation{inspect.signature(MLForecast.cross_validation)}")
import wntr
from wntr.sim import EpanetSimulator
print(f"wntr.sim.EpanetSimulator.run_sim{inspect.signature(EpanetSimulator.run_sim)}")
from scipy.optimize import minimize
print(f"scipy.optimize.minimize{inspect.signature(minimize)}")
