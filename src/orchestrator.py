import os
from typing import Any, Optional
from dotenv import load_dotenv
from google import genai
from src.agents.guardian import evaluar_ticket
from src.agents.ejecutor import clasificar_ticket
from src.agents.verificador import auditar_clasificacion


def crear_cliente() -> genai.Client:
    load_dotenv()
    return genai.Client(
        api_key=os.getenv("GEMINI_API_KEY"),
        http_options={"timeout": 60000},
    )


def procesar_ticket(
    ticket_id: str,
    texto_ticket: str,
    client: Optional[genai.Client] = None,
) -> dict[str, Any]:
    if client is None:
        client = crear_cliente()

    # 1. Etapa de Gobernanza (Agente Guardián)
    decision_guardian = evaluar_ticket(client, ticket_id, texto_ticket)

    if not decision_guardian.es_valido:
        return {
            "ticket_id": ticket_id,
            "estado_final": "ABSTENCION",
            "guardian": decision_guardian.model_dump(),
            "ejecutor": None,
            "verificador": None,
        }

    # 2. Etapa de Clasificación (Agente Ejecutor)
    clasificacion = clasificar_ticket(client, ticket_id, texto_ticket)

    # 3. Etapa de Auditoría (Agente Verificador)
    auditoria = auditar_clasificacion(client, ticket_id, texto_ticket, clasificacion)

    if not auditoria.aprobado or auditoria.requiere_revision_humana:
        estado_final = "REQUIERE_REVISION"
    else:
        estado_final = "CLASIFICADO_OK"

    return {
        "ticket_id": ticket_id,
        "estado_final": estado_final,
        "guardian": decision_guardian.model_dump(),
        "ejecutor": clasificacion.model_dump(),
        "verificador": auditoria.model_dump(),
    }