"""Ephemeral local review. Never write literal chains to stdout or files."""
import argparse
import json
import os
from pathlib import Path
import re
import socket
import stat
import struct
import unicodedata


WORD = re.compile(r'[A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9]+(?:-[A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9]+)*')
GRAMMAR = re.compile(r"""[A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9 "'()\-]{1,512}""")
OPERATORS = {'AND', 'OR', 'NOT'}
MAX_FRAME = 8192


def tokens(text):
    return [word.casefold() for word in WORD.findall(text)]


def unaccent(word):
    return ''.join(char for char in unicodedata.normalize('NFD', word.replace('ñ', '\ue000'))
                   if not unicodedata.combining(char)).replace('\ue000', 'ñ')


def strings(value):
    if isinstance(value, str):
        yield value
    elif type(value) is int:
        yield str(value)
    elif isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from strings(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from strings(item)


def safe_chain(chain, public_prompt, examples):
    """Discard rather than redact ambiguously. Proof is lexical, not semantic."""
    if not GRAMMAR.fullmatch(chain) or not chain.strip():
        return False
    allowed = set(tokens(public_prompt))
    allowed.update(unaccent(word) for word in tuple(allowed))
    literals = [word.casefold() for word in WORD.findall(chain) if word not in OPERATORS]
    if not literals or any(word not in allowed for word in literals):
        return False
    literals = [unaccent(word) for word in literals]
    protected = [[unaccent(word) for word in tokens(text)] for text in strings(examples)]
    singles = {row[0] for row in protected if len(row) == 1}
    private_pairs = {pair for row in protected for pair in zip(row, row[1:])}
    if any(word in singles for word in literals) or any(pair in private_pairs for pair in zip(literals, literals[1:])):
        return False
    return True


def socket_path(path):
    parent = path.parent.lstat()
    if not stat.S_ISDIR(parent.st_mode) or parent.st_uid != os.geteuid() or stat.S_IMODE(parent.st_mode) != 0o700:
        raise ValueError('Directorio de revisión no es privado.')
    return path


def receiver_path(path):
    info = socket_path(path).lstat()
    if not stat.S_ISSOCK(info.st_mode) or info.st_uid != os.geteuid():
        raise ValueError('Receptor local no verificado.')
    return path


def peer(sock):
    _, uid, _ = struct.unpack('3i', sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    if uid != os.geteuid():
        raise ValueError('Par local no autorizado.')


def read_frame(sock):
    with sock.makefile('rb') as stream:
        raw = stream.read(MAX_FRAME + 1)
    if not raw or len(raw) > MAX_FRAME:
        raise ValueError('Marco de revisión inválido.')
    return json.loads(raw)


def deliver(path, case_id, request, result):
    examples = [example.model_dump() for example in request.rag_examples]
    kept = [{'platform_id': item.plataforma_id, 'chain': item.cadena} for item in result.busquedas
            if safe_chain(item.cadena, request.prompt, examples)]
    rejected = len(result.busquedas) - len(kept)
    send(path, {'case_id': case_id, 'chains': kept, 'discarded': rejected})
    return {'canal': 'local_efimero', 'mostrables': len(kept), 'descartadas': rejected}


def send(path, frame):
    packet = json.dumps(frame).encode()
    if len(packet) > MAX_FRAME:
        raise ValueError('Marco de revisión demasiado grande.')
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.settimeout(3)
        client.connect(str(receiver_path(path)))
        peer(client)
        client.sendall(packet)
        client.shutdown(socket.SHUT_WR)
        if client.recv(2) != b'OK':
            raise ValueError('Revisor local no confirmó.')


def render(tty, frame):
    case_id = frame['case_id']
    if (not isinstance(case_id, str) or not re.fullmatch(r'CASE-0(?:0[1-9]|[12][0-9]|30)', case_id)
            or type(frame['discarded']) is not int or frame['discarded'] < 0
            or not isinstance(frame['chains'], list)):
        raise ValueError('Marco de revisión inválido.')
    rows = []
    for item in frame['chains']:
        pid, chain = item['platform_id'], item['chain']
        if (pid is not None and type(pid) is not int) or not isinstance(chain, str) or not GRAMMAR.fullmatch(chain):
            raise ValueError('Fila de revisión inválida.')
        rows.append(f'  {pid if pid is not None else "genérica"}: {chain}')
    tty.write('\n'.join([f'{case_id} (descartadas: {frame["discarded"]})', *rows]) + '\n')
    tty.flush()


def receive(server, tty, count):
    for index in range(count + 1):
        connection, _ = server.accept()
        with connection:
            connection.settimeout(3)
            peer(connection)
            frame = read_frame(connection)
            if index:
                render(tty, frame)
            elif frame != {'control': 'ready'}:
                raise ValueError('Revisor requiere verificación inicial.')
            connection.sendall(b'OK')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--socket', type=Path, required=True)
    parser.add_argument('--count', type=int, default=5, choices=range(1, 31))
    args = parser.parse_args()
    try:
        if not all(os.isatty(fd) for fd in (0, 1, 2)):
            raise ValueError('Revisión exige un TTY local sin redirección.')
        path = socket_path(args.socket)
        os.umask(0o077)
        with open('/dev/tty', 'w', encoding='utf-8') as tty, socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server:
            server.bind(str(path))
            try:
                server.listen(1)
                tty.write('Revisión local: esperando runner; no grabe esta terminal.\n')
                tty.flush()
                receive(server, tty, args.count)
            finally:
                path.unlink()
    except (Exception, KeyboardInterrupt):
        parser.exit(2, 'Revisión local: BLOCKED (canal no comprobado o interrumpido).\n')


if __name__ == '__main__':
    main()
