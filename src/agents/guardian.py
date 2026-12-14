import time
from google import genai
from google.genai import types
from src.schemas import DecisionGuardian
from src.logger import registrar_evento

MODELO_GUARDIAN = "gemini-3.5-flash-lite"

SYSTEM_PROMPT = """
Eres el Agente Guardián de un sistema de soporte técnico con gobernanza estricta.
Tu única tarea es evaluar si el ticket entrante contiene información mínima suficiente para ser clasificado sin adivinar ni inventar datos.

Criterios de validez:
1. Debe describir un problema, falla o solicitud concreta.
2. Debe mencionar el sistema, servicio, equipo o área afectada.

Si el mensaje es demasiado vago (ej. "no funciona", "ayuda urgente", "tengo un problema"), responde con es_valido=False, explica el motivo de abstención y lista qué datos específicos faltan.
No intentes clasificar el ticket; solo valida si puede pasar a la siguiente etapa.
"""


def evaluar_ticket(client: genai.Client, ticket_id: str, texto_ticket: str) -> DecisionGuardian:
    inicio = time.perf_counter()
    response = client.models.generate_content(
        model=MODELO_GUARDIAN,
        contents=f"Ticket entrante:\n{texto_ticket}",
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            response_mime_type="application/json",
            response_schema=DecisionGuardian,
            temperature=0.0,
        ),
    )
    latencia_ms = (time.perf_counter() - inicio) * 1000

    decision = DecisionGuardian.model_validate_json(response.text)
    estado = "APROBADO_GUARDIAN" if decision.es_valido else "ABSTENCION_GUARDIAN"

    registrar_evento(
        ticket_id=ticket_id,
        agente="Guardian",
        modelo=MODELO_GUARDIAN,
        tokens_entrada=response.usage_metadata.prompt_token_count or 0,
        tokens_salida=response.usage_metadata.candidates_token_count or 0,
        latencia_ms=latencia_ms,
        estado=estado,
        salida=decision.model_dump(),
    )
    return decision