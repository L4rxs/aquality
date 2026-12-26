# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Simple in-memory rate limiter for public endpoints."""

import time
from collections import defaultdict

from fastapi import HTTPException, Request


class RateLimiter:
    def __init__(self, max_requests: int = 60, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window = window_seconds
        self.requests: defaultdict[str, list[float]] = defaultdict(list)
        self._next_purge = 0.0

    def _purge(self, now: float) -> None:
        """Once per window, forgets the IPs without recent requests (S0, P3-01)."""
        if now < self._next_purge:
            return
        self._next_purge = now + self.window
        for ip, marks in list(self.requests.items()):
            if not marks or now - marks[-1] >= self.window:
                self.requests.pop(ip, None)

    def check(self, request: Request):
        client_ip = request.client.host if request.client else "unknown"
        now = time.time()

        self._purge(now)
        # Limpiar requests antiguos
        self.requests[client_ip] = [t for t in self.requests[client_ip] if now - t < self.window]

        if len(self.requests[client_ip]) >= self.max_requests:
            raise HTTPException(
                status_code=429, detail=f"Rate limit exceeded: {self.max_requests} requests per {self.window}s"
            )

        self.requests[client_ip].append(now)


# Global instance for /health (60 requests per minute per IP)
health_limiter = RateLimiter(max_requests=60, window_seconds=60)
