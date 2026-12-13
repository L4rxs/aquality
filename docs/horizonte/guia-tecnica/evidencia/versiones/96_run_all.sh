#!/usr/bin/env bash
S=/home/claude/spikes/versiones/scripts/spike_grupo.sh
M=/home/claude/spikes/versiones/scripts/meta.py
V() { echo "import subprocess,sys; subprocess.run([sys.executable,'-I','$M',$1])"; }
$S 10_mcp "import mcp, importlib.metadata as md; print('mcp', md.version('mcp')); import mcp.server as s, pkgutil; print('submódulos mcp.server:', sorted(m.name for m in pkgutil.iter_modules(s.__path__))); 
try:
  from mcp.server.fastmcp import FastMCP; print('mcp.server.fastmcp.FastMCP: existe')
except Exception as e: print('mcp.server.fastmcp.FastMCP: NO', type(e).__name__, e)
try:
  from mcp.server import MCPServer; print('mcp.server.MCPServer: existe')
except Exception as e: print('mcp.server.MCPServer: NO', type(e).__name__, e)
$(V "'mcp'")" 'mcp==2.3.0'
$S 11_fastmcp "import fastmcp; print('fastmcp', fastmcp.__version__); $(V "'fastmcp','mcp'")" 'fastmcp==4.2.9'
$S 12_pydantic_ai_slim_openai_mcp "import os; os.environ['PYDANTIC_AI_NO_VERSION_CHECK']='1'; os.environ['PYDANTIC_AI_NO_BANNER']='1'; import pydantic_ai, importlib.metadata as md; print('pydantic_ai', md.version('pydantic-ai-slim')); from pydantic_ai.models.openai import OpenAIChatModel; print('OpenAIChatModel OK'); import pydantic_ai.mcp as m; print('pydantic_ai.mcp OK', [n for n in dir(m) if n.startswith('MCPServer')]); import pydantic_ai.providers as p, pkgutil; print('proveedores:', sorted(x.name for x in pkgutil.iter_modules(p.__path__))); $(V "'pydantic-ai-slim','openai','mcp'")" 'pydantic-ai-slim[openai,mcp]==2.81.0'
$S 13_pydantic_ai_completo "import os; os.environ['PYDANTIC_AI_NO_VERSION_CHECK']='1'; os.environ['PYDANTIC_AI_NO_BANNER']='1'; import pydantic_ai, importlib.metadata as md; print('pydantic-ai', md.version('pydantic-ai')); $(V "'pydantic-ai','pydantic-ai-slim'")" 'pydantic-ai==2.81.0'
$S 14_langgraph "import langgraph, importlib.metadata as md; print('langgraph', md.version('langgraph')); from langgraph.graph import StateGraph; print('StateGraph OK'); $(V "'langgraph','langchain-core'")" 'langgraph==1.3.3'
$S 15_inspect_ai "import inspect_ai; print('inspect_ai', inspect_ai.__version__); $(V "'inspect-ai'")" 'inspect-ai==0.3.297'
$S 16_presidio "import presidio_analyzer, presidio_anonymizer, spacy, importlib.metadata as md; print('presidio-analyzer', md.version('presidio-analyzer'), 'presidio-anonymizer', md.version('presidio-anonymizer'), 'spacy', spacy.__version__); $(V "'presidio-analyzer','presidio-anonymizer','spacy'")" 'presidio-analyzer==2.2.366' 'presidio-anonymizer==2.2.366'
$S 17_spacy "import spacy; print('spacy', spacy.__version__); nlp=spacy.blank('es'); print('spacy.blank(es) OK:', [t.text for t in nlp('Calle 10 # 5-20, Montería')]); $(V "'spacy','thinc'")" 'spacy==3.8.21'
$S 20_statsforecast "import statsforecast; print('statsforecast', statsforecast.__version__); from statsforecast.models import MSTL, AutoETS; print('MSTL/AutoETS OK'); $(V "'statsforecast','numpy','pandas','scipy','numba','coreforecast','utilsforecast'")" 'statsforecast==2.1.1'
$S 21_mlforecast_lightgbm "import mlforecast, lightgbm, utilsforecast, sklearn; print('mlforecast', mlforecast.__version__, 'lightgbm', lightgbm.__version__, 'utilsforecast', utilsforecast.__version__, 'sklearn', sklearn.__version__); $(V "'mlforecast','lightgbm','utilsforecast','scikit-learn','numpy','pandas','scipy'")" 'mlforecast==1.1.0' 'lightgbm==4.7.0'
$S 22_scikit_learn "import sklearn; print('scikit-learn', sklearn.__version__); $(V "'scikit-learn','scipy','numpy'")" 'scikit-learn==1.10.0'
$S 23_epanet_plus "import epanet_plus, importlib.metadata as md; print('epanet-plus', md.version('epanet-plus')); print([n for n in dir(epanet_plus) if not n.startswith('_')][:15]); $(V "'epanet-plus','numpy'")" 'epanet-plus==0.3.3'
$S 30_asyncua "import asyncua, importlib.metadata as md; print('asyncua', md.version('asyncua')); from asyncua import Client; print('Client OK'); $(V "'asyncua','cryptography','aiofiles'")" 'asyncua==2.2.0'
$S 31_mqtt "import aiomqtt, paho.mqtt, importlib.metadata as md; print('aiomqtt', md.version('aiomqtt'), 'paho-mqtt', md.version('paho-mqtt')); $(V "'aiomqtt','paho-mqtt'")" 'aiomqtt==2.5.1' 'paho-mqtt==2.2.0'
$S 32_pymodbus "import pymodbus; print('pymodbus', pymodbus.__version__); from pymodbus.client import AsyncModbusTcpClient; print('AsyncModbusTcpClient OK'); $(V "'pymodbus'")" 'pymodbus==3.16.3'
$S 40_pyomo_highspy "import pyomo, pyomo.environ as pyo, highspy, importlib.metadata as md; print('pyomo', md.version('pyomo'), 'highspy', md.version('highspy')); print('appsi_highs disponible:', pyo.SolverFactory('appsi_highs').available(exception_flag=False)); $(V "'pyomo','highspy'")" 'pyomo==6.11.0' 'highspy==1.16.1'
$S 41_ortools "import ortools; print('ortools', ortools.__version__); from ortools.sat.python import cp_model; print('cp_model OK'); $(V "'ortools','protobuf','numpy','pandas'")" 'ortools==9.15.6755'
$S 42_pymoo "import pymoo; from pymoo.version import __version__ as v; print('pymoo', v); from pymoo.algorithms.moo.nsga2 import NSGA2; print('NSGA2 OK'); $(V "'pymoo'")" 'pymoo==0.6.2'
$S 43_chama "import chama, importlib.metadata as md; print('chama', md.version('chama')); $(V "'chama','pyomo','wntr'")" 'chama==0.3.0'
$S 44_epyt_flow "import epyt_flow, importlib.metadata as md; print('epyt-flow', md.version('epyt-flow')); $(V "'epyt-flow','epanet-plus','scikit-learn'")" 'epyt-flow==0.17.5'
