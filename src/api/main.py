from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from api.routers import municipios, nodos, simulaciones

app = FastAPI(
    title="BlueMetrics API",
    version="0.1.0",
    description="Gemelo Digital Hidráulico"
)

# Configuración CORS permisiva para desarrollo local
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Inclusión de enrutadores
app.include_router(municipios.router)
app.include_router(nodos.router)
app.include_router(simulaciones.router)

@app.get("/health", tags=["system"])
def health_check():
    """Endpoint de comprobación de salud del sistema."""
    return {"status": "healthy", "version": "0.1.0"}
