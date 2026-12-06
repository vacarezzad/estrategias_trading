"""Registros de solo agregado con cadena de hashes (cada fila sella a la anterior).

Cada CSV tiene dos columnas finales: `hash_prev` y `hash` = sha256(hash_prev + JSON canónico de la fila).
Modificar, borrar o reordenar una fila rompe la cadena desde ese punto y `verify()` lo detecta.
Nunca se reescribe un archivo existente: solo se agregan filas al final.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import os

GENESIS = "0" * 64


def _canon(row: dict) -> str:
    def norm(v):
        if v is None:
            return ""
        if isinstance(v, float):
            if math.isnan(v):
                return ""
            return repr(round(v, 10))
        if isinstance(v, bool):
            return "True" if v else "False"
        return str(v)
    return json.dumps({k: norm(v) for k, v in row.items() if k not in ("hash", "hash_prev")}, sort_keys=True,
                      ensure_ascii=False)


def row_hash(prev: str, row: dict) -> str:
    return hashlib.sha256((prev + _canon(row)).encode("utf-8")).hexdigest()


def read(path: str) -> list[dict]:
    if not os.path.exists(path):
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def last_hash(path: str) -> str:
    rows = read(path)
    return rows[-1]["hash"] if rows else GENESIS


def append(path: str, rows: list[dict]) -> int:
    """Agrega filas selladas. Si el archivo existe, respeta su encabezado (columnas nuevas no se admiten)."""
    if not rows:
        return 0
    os.makedirs(os.path.dirname(path), exist_ok=True)
    exists = os.path.exists(path) and os.path.getsize(path) > 0
    if exists:
        with open(path, newline="", encoding="utf-8") as f:
            header = next(csv.reader(f))
        fields = [h for h in header if h not in ("hash_prev", "hash")]
    else:
        fields = list(rows[0].keys())
    prev = last_hash(path)
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if not exists:
            w.writerow(fields + ["hash_prev", "hash"])
        for r in rows:
            extra = set(r) - set(fields)
            if extra:
                raise ValueError(f"{os.path.basename(path)}: columnas no previstas {sorted(extra)}")
            full = {k: r.get(k, "") for k in fields}
            # el hash se calcula sobre la forma en que la fila queda escrita (texto), para que la verificación
            # desde el CSV dé exactamente lo mismo
            written = {k: _to_text(v) for k, v in full.items()}
            h = row_hash(prev, written)
            w.writerow([written[k] for k in fields] + [prev, h])
            prev = h
    return len(rows)


def _to_text(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "True" if v else "False"
    if isinstance(v, float):
        if math.isnan(v):
            return ""
        return repr(round(v, 10))
    return str(v)


def verify(path: str) -> tuple[bool, int, str]:
    """Devuelve (ok, filas, mensaje)."""
    rows = read(path)
    prev = GENESIS
    for i, r in enumerate(rows):
        if r.get("hash_prev") != prev:
            return False, len(rows), f"fila {i + 2}: hash_prev no coincide (cadena cortada)"
        h = row_hash(prev, {k: v for k, v in r.items() if k not in ("hash", "hash_prev")})
        if h != r.get("hash"):
            return False, len(rows), f"fila {i + 2}: contenido modificado"
        prev = h
    return True, len(rows), "ok"
