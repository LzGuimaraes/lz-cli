"""Transporte restrito a destinos conhecidos, sem proxies ou redirecionamentos."""

import http.client
import json
import socket
from contextlib import contextmanager
from threading import Event, Lock, Timer

from ..core import LzError

MAX_RESPONSE = 8 * 1024 * 1024
LIMIT_HEADERS = ("retry-after", "x-ratelimit-limit-requests", "x-ratelimit-remaining-requests",
                 "x-ratelimit-limit-tokens", "x-ratelimit-remaining-tokens",
                 "x-ratelimit-reset-requests", "x-ratelimit-reset-tokens")


class ProviderError(LzError):
    def __init__(self, message, *, limits=None, retryable=False):
        super().__init__(message)
        self.limits = limits or {}
        self.retryable = retryable


class Cancellation:
    def __init__(self):
        self.event = Event()
        self.lock = Lock()
        self.interrupt = None

    def check(self):
        if self.event.is_set():
            raise LzError("Requisição cancelada.")

    def cancel(self):
        with self.lock:
            self.event.set()
            if self.interrupt:
                self.interrupt()

    @contextmanager
    def bind(self, interrupt):
        with self.lock:
            self.check()
            self.interrupt = interrupt
        try:
            yield
        finally:
            with self.lock:
                self.interrupt = None


def limits(response):
    result = {}
    for key in LIMIT_HEADERS:
        value = response.getheader(key)
        if value and len(value) <= 50 and all(ch.isascii() and (ch.isdigit() or ch in ".dhms ") for ch in value):
            result[key] = value
    return result


def error_for(status, quota=None):
    if status == 429:
        return ProviderError("O provedor atingiu um limite de requisições ou de tokens.",
                             limits=quota, retryable=True)
    if status in {401, 403}:
        return ProviderError("O provedor recusou a autenticação ou o acesso ao modelo.")
    if status == 402:
        return ProviderError("O provedor indicou saldo ou autorização de cobrança insuficiente.")
    if status == 404:
        return ProviderError("O modelo ou recurso informado está indisponível.")
    if 300 <= status < 400:
        return ProviderError("O provedor tentou redirecionar a requisição.")
    return ProviderError(f"O provedor respondeu com erro HTTP {status}.", retryable=status >= 500)


@contextmanager
def request(endpoint, path, headers, cancel, payload=None):
    host, port, tls = endpoint
    connect = http.client.HTTPSConnection if tls else http.client.HTTPConnection
    connection = connect(host, port, timeout=10)
    expired = Event()
    try:
        cancel.check()
        connection.connect()
        conn_socket = connection.sock
        conn_socket.settimeout(90 if not tls else 45)

        def interrupt():
            try:
                conn_socket.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

        def timeout():
            expired.set()
            interrupt()

        with cancel.bind(interrupt):
            timer = Timer(120, timeout)
            timer.daemon = True
            timer.start()
            try:
                body = None if payload is None else json.dumps(payload, ensure_ascii=True).encode("utf-8")
                connection.request("GET" if payload is None else "POST", path, body=body, headers={
                    "Content-Type": "application/json", "Accept": "*/*", **headers,
                })
                with connection.getresponse() as response:
                    if not 200 <= response.status < 300:
                        raise error_for(response.status, limits(response))
                    yield response
                    cancel.check()
                    if expired.is_set():
                        raise ProviderError("Tempo limite do provedor atingido.", retryable=True)
            finally:
                timer.cancel()
    except (OSError, http.client.HTTPException):
        cancel.check()
        message = ("Tempo limite do provedor atingido." if expired.is_set()
                   else "Conexão com o provedor indisponível ou interrompida.")
        raise ProviderError(message, retryable=True) from None
    finally:
        connection.close()


def decode(raw, *, check_error=True):
    try:
        data = json.loads(raw)
    except (UnicodeError, ValueError, RecursionError):
        raise ProviderError("O provedor retornou dados inválidos.") from None
    if not isinstance(data, dict):
        raise ProviderError("O formato da resposta do provedor é incompatível.")
    if check_error and "error" in data:
        error = data["error"]
        if isinstance(error, dict) and type(error.get("code")) is int:
            raise error_for(error["code"])
        raise ProviderError("O provedor informou uma falha ao gerar a resposta.")
    return data


def json_response(response):
    raw = response.read(MAX_RESPONSE + 1)
    if len(raw) > MAX_RESPONSE:
        raise ProviderError("A resposta excedeu o tamanho permitido.")
    return decode(raw)


def events(response, protocol, cancel):
    total = 0
    while line := response.readline(MAX_RESPONSE - total + 1):
        cancel.check()
        total += len(line)
        if total > MAX_RESPONSE:
            raise ProviderError("A resposta excedeu o tamanho permitido.")
        if protocol == "sse":
            if not line.startswith(b"data:"):
                continue
            line = line[5:]
        line = line.strip()
        if line == b"[DONE]":
            return
        if line:
            yield decode(line)
