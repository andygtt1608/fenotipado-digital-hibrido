@echo off
REM Publica el servidor en internet por Cloudflare Tunnel (HTTPS)
REM Requiere haber creado el tunel "fenotipado" (ver DESPLIEGUE.md)
cloudflared tunnel run fenotipado
pause
