import time
from google import genai
from google.genai import types
from src.schemas import ClasificacionEjecutor
from src.logger import registrar_evento

MODELO_EJECUTOR = "gemini-3.1-flash-lite"

SYSTEM_PROMPT = """
Eres el Agente Ejecutor encargado de clasificar tickets de soporte técnico previamente validados.
Clasifica el ticket en una de las categorías permitidas, asigna su prioridad, define el equipo resolutor y redacta una justificación breve.

Reglas estrictas:
- Básate ÚNICAMENTE en los hechos explícitos del ticket.
- No asumas causas técnicas ni datos que no estén escritos en el texto.
"""


def clasificar_ticket(client: genai.Client, ticket_id: str, texto_ticket: str) -> ClasificacionEjecutor:
    inicio = time.perf_counter()
    response = client.models.generate_content(
        model=MODELO_EJECUTOR,
        contents=f"Ticket validado:\n{texto_ticket}",
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            response_mime_type="application/json",
            response_schema=ClasificacionEjecutor,
            temperature=0.0,
        ),
    )
    latencia_ms = (time.perf_counter() - inicio) * 1000

    clasificacion = ClasificacionEjecutor.model_validate_json(response.text)

    registrar_evento(
        ticket_id=ticket_id,
        agente="Ejecutor",
        modelo=MODELO_EJECUTOR,
        tokens_entrada=response.usage_metadata.prompt_token_count or 0,
        tokens_salida=response.usage_metadata.candidates_token_count or 0,
        latencia_ms=latencia_ms,
        estado="CLASIFICADO",
        salida=clasificacion.model_dump(),
    )
    return clasificacion