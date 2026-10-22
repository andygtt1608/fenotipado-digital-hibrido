"""
Arranca el servidor de Fenotipado Digital.

    python -m server.run            # producción (detrás del túnel)
    python -m server.run --reload   # desarrollo

Escucha SOLO en 127.0.0.1: el acceso desde internet entra por
Cloudflare Tunnel, que se conecta localmente. Así el puerto nunca
queda abierto en tu red ni en tu módem.
"""

from __future__ import annotations

import argparse

import uvicorn


def main() -> None:
    parser = argparse.ArgumentParser(description="Servidor Fenotipado Digital")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--reload", action="store_true")
    args = parser.parse_args()

    uvicorn.run(
        "server.api:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        proxy_headers=True,
        forwarded_allow_ips="127.0.0.1",
        server_header=False,
    )


if __name__ == "__main__":
    main()
