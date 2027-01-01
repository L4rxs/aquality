# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Assistant engine (E3a): sessions, orchestrator and figure verifier.

Nothing is imported here on purpose: the evaluation bank loads ``verifier`` in an environment without the product's
dependencies, and only the ``agents`` worker pays for the import of the model library.
"""
