#!/usr/bin/env python3
"""Puente de proxy local sin autenticacion -> proxy del entorno con auth.

Algunas herramientas de la toolchain (arduino-cli/Go, Maven/Java) no usan el
proxy autenticado de https_proxy y fallan al descargar indices con errores
TLS ("first record does not look like a TLS handshake"). Este puente escucha
solo en 127.0.0.1, reenvia CONNECT/HTTP al proxy del entorno anadiendo la
credencial que ya vive en el entorno, y no escribe ninguna credencial en
disco ni en logs (solo metodo y destino).

Uso (lo levanta scripts/bootstrap_toolchain.sh cuando hace falta):
    python3 scripts/proxy_bridge.py            # 127.0.0.1:18080
    LAZARILLO_PROXY_BRIDGE_PORT=18081 python3 scripts/proxy_bridge.py
Despues: export https_proxy=http://127.0.0.1:18080 (y http_proxy/HTTPS_PROXY)
para la herramienta que no sepa usar el proxy autenticado.
"""
import base64
import os
import select
import socket
import sys
import threading
import urllib.parse


def upstream():
    raw = os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY") or ""
    url = urllib.parse.urlparse(raw)
    if not url.hostname or not url.port:
        sys.exit("ERROR: https_proxy no define un proxy host:puerto")
    auth = ""
    if url.username:
        user = urllib.parse.unquote(url.username)
        password = urllib.parse.unquote(url.password or "")
        auth = base64.b64encode(f"{user}:{password}".encode()).decode()
    return (url.hostname, url.port), auth


UPSTREAM, AUTH = upstream()


def relay(a, b):
    try:
        while True:
            ready, _, _ = select.select([a, b], [], [], 60)
            if not ready:
                break
            for sock in ready:
                data = sock.recv(65536)
                if not data:
                    return
                (b if sock is a else a).sendall(data)
    except OSError:
        pass
    finally:
        for sock in (a, b):
            try:
                sock.close()
            except OSError:
                pass


def handle(client):
    try:
        data = b""
        while b"\r\n\r\n" not in data:
            chunk = client.recv(4096)
            if not chunk:
                return
            data += chunk
        head, rest = data.split(b"\r\n\r\n", 1)
        line = head.split(b"\r\n")[0].decode("latin1")
        parts = line.split(" ")
        print("REQ", parts[0], parts[1] if len(parts) > 1 else "", flush=True)
        up = socket.create_connection(UPSTREAM, timeout=30)
        auth_header = f"Proxy-Authorization: Basic {AUTH}\r\n" if AUTH else ""
        if parts[0] == "CONNECT":
            up.sendall(
                f"CONNECT {parts[1]} HTTP/1.1\r\nHost: {parts[1]}\r\n"
                f"{auth_header}Proxy-Connection: keep-alive\r\n\r\n".encode()
            )
            resp = b""
            while b"\r\n\r\n" not in resp:
                chunk = up.recv(4096)
                if not chunk:
                    return
                resp += chunk
            if b" 200" not in resp.split(b"\r\n")[0]:
                client.sendall(resp)
                return
            client.sendall(b"HTTP/1.1 200 Connection Established\r\n"
                           b"Proxy-Connection: keep-alive\r\n\r\n")
            leftover = resp.split(b"\r\n\r\n", 1)[1]
            if leftover:
                client.sendall(leftover)
            if rest:
                up.sendall(rest)
        else:
            lines = head.split(b"\r\n")
            if AUTH:
                lines.insert(1, f"Proxy-Authorization: Basic {AUTH}".encode())
            up.sendall(b"\r\n".join(lines) + b"\r\n\r\n" + rest)
        relay(client, up)
    except Exception as exc:  # noqa: BLE001 - puente local, log y cerrar
        print("bridge err", repr(exc)[:200], flush=True)
        try:
            client.close()
        except OSError:
            pass


def main():
    port = int(os.environ.get("LAZARILLO_PROXY_BRIDGE_PORT", "18080"))
    server = socket.socket()
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("127.0.0.1", port))
    server.listen(64)
    print(f"bridge 127.0.0.1:{port} -> {UPSTREAM[0]}:{UPSTREAM[1]}", flush=True)
    while True:
        client, _ = server.accept()
        threading.Thread(target=handle, args=(client,), daemon=True).start()


if __name__ == "__main__":
    main()
