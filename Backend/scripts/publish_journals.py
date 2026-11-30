#!/usr/bin/env python3
"""Sube una imagen y publica journals mediante una sesión HTTP compartida.

    python Backend/scripts/publish_journals.py --email admin@example.com --image ./waos.jpg

Requiere httpx>=0.27. La contraseña se pide sin mostrarla o se lee de
BIBLIOTECA_PASSWORD. Ver --help para limitar o simular una ejecución.
"""

import argparse
import asyncio
from copy import copy
import getpass
from html import unescape
from http.cookies import SimpleCookie
import ipaddress
import math
import mimetypes
import os
from pathlib import Path
import re
import sys
import time

import httpx


class PublicationError(Exception):
    """Error de la API que puede mostrarse sin imprimir credenciales."""


def is_local_http(url):
    """Limita la compatibilidad con cookies Secure por HTTP a loopback."""
    if url.scheme != "http":
        return False
    if url.host == "localhost":
        return True
    try:
        return ipaddress.ip_address(url.host).is_loopback
    except ValueError:
        return False


def response_error(response):
    if "text/html" in response.headers.get("content-type", "").lower():
        if response.status_code == 403 and "CSRF" in response.text:
            # Django incluye el motivo en <pre> cuando DEBUG=True. No truncar
            # el HTML antes del motivo ni imprimir toda la página de error.
            reason = re.search(r"<pre\b[^>]*>(.*?)</pre>", response.text, re.DOTALL | re.IGNORECASE)
            detail = "Verificación CSRF fallida."
            if reason:
                detail += " " + unescape(re.sub(r"<[^>]+>", "", reason.group(1))).strip()[:500]
            return detail + " Revisa el origen, el nombre y el alcance de la cookie CSRF."
        return "El servidor devolvió una página HTML de error; revisa sus registros."
    return response.text[:1200]


class Publisher:
    def __init__(self, client, csrf_cookie="csrftoken"):
        self.client = client
        self.csrf_cookie = csrf_cookie

    async def request(self, method, path, **kwargs):
        request = self.client.build_request(
            method, path, headers={"Referer": str(self.client.base_url)}, **kwargs,
        )
        if is_local_http(request.url):
            # Django puede marcar CSRF y sesión Secure incluso en localhost
            # sin TLS. Aplicar la excepción solo a esta petición local, sin
            # modificar las cookies originales ni su protección para HTTPS.
            local_cookies = httpx.Cookies()
            for cookie in self.client.cookies.jar:
                local_cookie = copy(cookie)
                local_cookie.secure = False
                local_cookies.jar.set_cookie(local_cookie)
            request.headers.pop("Cookie", None)
            # CookieJar sigue comprobando dominio, path y expiración.
            local_cookies.set_cookie_header(request)
        if method != "GET":
            cookies = SimpleCookie()
            cookies.load(request.headers.get("Cookie", ""))
            token = cookies.get(self.csrf_cookie)
            if token is None:
                raise PublicationError(
                    f"La petición no contiene la cookie CSRF '{self.csrf_cookie}'. "
                    "Comprueba su nombre, dominio y ruta; las cookies Secure "
                    "requieren HTTPS fuera de localhost/loopback."
                )
            request.headers["X-CSRFToken"] = token.value
        # No repetir POST automáticamente: un timeout puede ocurrir después
        # de que el servidor haya guardado la imagen o publicado la revista.
        response = await self.client.send(request)
        if not response.is_success:
            raise PublicationError(
                f"{method} {path}: HTTP {response.status_code}: {response_error(response)}"
            )
        return response

    async def login(self, email, password):
        await self.request("GET", "accounts/auth/csrf/")
        response = await self.request(
            "POST", "accounts/auth/login/", data={"email": email, "password": password}
        )
        data = response.json()
        if data.get("must_change_password"):
            raise PublicationError("La cuenta requiere cambiar su contraseña desde la aplicación.")
        if data.get("mfa_required") and not data.get("mfa_satisfied"):
            if data.get("mfa_enrollment_required"):
                raise PublicationError("Configura MFA desde la aplicación antes de usar el script.")
            code = getpass.getpass("Código MFA: ")
            await self.request("POST", "accounts/auth/mfa/challenge/", json={"code": code})

    async def collect_ids(self, selection="all", limit=None):
        # Una lista completa previa a las escrituras evita saltos cuando la
        # publicación modifica el conjunto filtrado o el orden del listado.
        ids = []
        seen = set()
        page = 1
        while True:
            params = {"page": page, "page_size": 100, "ordering": "created_at"}
            if selection != "all":
                params["status"] = selection
            response = await self.request("GET", "journals/", params=params)
            data = response.json()
            for journal in data["results"]:
                journal_id = journal["id"]
                if journal_id not in seen:
                    ids.append(journal_id)
                    seen.add(journal_id)
                    if limit is not None and len(ids) >= limit:
                        return ids
            if not data.get("next"):
                return ids
            # Se usa el mismo origen configurado, aunque next contenga un
            # hostname interno del proxy o del contenedor.
            page += 1

    async def publish_all(self, ids, image_name, image_bytes, concurrency):
        mime = mimetypes.guess_type(image_name)[0] or "application/octet-stream"
        queue = asyncio.Queue()
        for journal_id in ids:
            queue.put_nowait(journal_id)
        failures = []
        succeeded = 0
        completed = 0

        async def worker():
            nonlocal succeeded, completed
            while True:
                try:
                    journal_id = queue.get_nowait()
                except asyncio.QueueEmpty:
                    return
                stage = "imagen"
                try:
                    await self.request(
                        "POST", f"journals/{journal_id}/image/",
                        files={"image": (image_name, image_bytes, mime)},
                    )
                    stage = "publicación"
                    await self.request("POST", f"journals/{journal_id}/publish/")
                except (httpx.RequestError, PublicationError) as exc:
                    failures.append(journal_id)
                    completed += 1
                    print(
                        f"[{completed}/{len(ids)}] ERROR journal {journal_id} ({stage}): {exc}",
                        file=sys.stderr, flush=True,
                    )
                else:
                    succeeded += 1
                    completed += 1
                    print(f"[{completed}/{len(ids)}] Publicado journal {journal_id}", flush=True)

        await asyncio.gather(*(worker() for _ in range(min(concurrency, len(ids)))))
        return succeeded, failures


def positive_int(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("Debe ser mayor que cero.")
    return number


def positive_timeout(value):
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError("Debe ser un número finito mayor que cero.")
    return number


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=os.getenv("BIBLIOTECA_API_URL", "http://localhost:8000/api"))
    parser.add_argument("--email", default=os.getenv("BIBLIOTECA_EMAIL"))
    parser.add_argument("--image", type=Path, default=Path("waos.jpg"))
    parser.add_argument("--concurrency", type=positive_int, default=4, help="Journals simultáneos (4).")
    parser.add_argument("--timeout", type=positive_timeout, default=60, help="Timeout por operación de red (60 s).")
    parser.add_argument("--limit", type=positive_int, help="Procesar solo los primeros N journals.")
    parser.add_argument(
        "--selection", choices=("all", "pending", "deactivated"), default="all",
        help="all reproduce el shell; pending selecciona solo pendientes de validación.",
    )
    parser.add_argument("--csrf-cookie", default="csrftoken", help="Nombre de la cookie CSRF configurada.")
    parser.add_argument("--dry-run", action="store_true", help="Inicia sesión y lista IDs sin subir ni publicar.")
    args = parser.parse_args(argv)
    if not args.email:
        parser.error("Indica --email o define BIBLIOTECA_EMAIL.")
    url = httpx.URL(args.url)
    if url.scheme not in ("http", "https") or not url.host or url.query or url.fragment or url.userinfo:
        parser.error("--url debe ser una URL http(s) de la API sin credenciales, query ni fragmento.")
    return args


async def run(args):
    # La imagen se lee una vez y sus bytes se reutilizan para todas las subidas.
    image_bytes = None if args.dry_run else args.image.read_bytes()
    password = os.getenv("BIBLIOTECA_PASSWORD") or getpass.getpass("Contraseña: ")
    started = time.perf_counter()
    async with httpx.AsyncClient(
        base_url=args.url.rstrip("/") + "/",
        timeout=args.timeout,
        limits=httpx.Limits(
            max_connections=args.concurrency, max_keepalive_connections=args.concurrency,
        ),
        follow_redirects=False,
    ) as client:
        publisher = Publisher(client, args.csrf_cookie)
        await publisher.login(args.email, password)
        ids = await publisher.collect_ids(args.selection, args.limit)
        print(f"Journals seleccionados: {len(ids)}", flush=True)
        if args.dry_run:
            print("IDs:", ", ".join(map(str, ids)))
            return 0
        succeeded, failures = await publisher.publish_all(
            ids, args.image.name, image_bytes, args.concurrency,
        )
    elapsed = time.perf_counter() - started
    print(f"Finalizado en {elapsed:.1f} s: {succeeded} publicados, {len(failures)} fallidos.")
    if failures:
        print("IDs fallidos:", ", ".join(map(str, failures)))
        return 1
    return 0


def main():
    args = parse_args()
    try:
        return asyncio.run(run(args))
    except (OSError, EOFError, ValueError, httpx.RequestError, PublicationError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nInterrumpido. Algunas solicitudes pueden haberse guardado en el servidor.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
