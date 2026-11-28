# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Rate limiter simple en memoria para endpoints públicos."""
from fastapi import Request, HTTPException
from collections import defaultdict
import time

class RateLimiter:
    def __init__(self, max_requests: int = 60, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window = window_seconds
        self.requests = defaultdict(list)
    
    def check(self, request: Request):
        client_ip = request.client.host if request.client else "unknown"
        now = time.time()
        
        # Limpiar requests antiguos
        self.requests[client_ip] = [
            t for t in self.requests[client_ip]
            if now - t < self.window
        ]
        
        if len(self.requests[client_ip]) >= self.max_requests:
            raise HTTPException(
                status_code=429,
                detail=f"Rate limit exceeded: {self.max_requests} requests per {self.window}s"
            )
        
        self.requests[client_ip].append(now)

# Instancia global para /health (60 requests por minuto por IP)
health_limiter = RateLimiter(max_requests=60, window_seconds=60)
