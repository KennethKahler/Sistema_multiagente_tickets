import json
import os
from datetime import datetime, timezone
from typing import Any


LOG_PATH = os.path.join("data", "auditoria_tickets.jsonl")


def registrar_evento(
    ticket_id: str,
    agente: str,
    modelo: str,
    tokens_entrada: int,
    tokens_salida: int,
    latencia_ms: float,
    estado: str,
    salida: dict[str, Any],
) -> None:
    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)

    registro = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "ticket_id": ticket_id,
        "agente": agente,
        "modelo": modelo,
        "tokens_entrada": tokens_entrada,
        "tokens_salida": tokens_salida,
        "tokens_total": tokens_entrada + tokens_salida,
        "latencia_ms": round(latencia_ms, 2),
        "estado": estado,
        "salida": salida,
    }

    with open(LOG_PATH, "a", encoding="utf-8") as archivo:
        archivo.write(json.dumps(registro, ensure_ascii=False) + "\n")