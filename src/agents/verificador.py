import time
from google import genai
from google.genai import types
from src.schemas import ClasificacionEjecutor, AuditoriaVerificador
from src.logger import registrar_evento

MODELO_VERIFICADOR = "gemini-3.7-flash"

SYSTEM_PROMPT = """
Eres el Agente Verificador de gobernanza y control de calidad.
Tu tarea es auditar la clasificación generada por el Agente Ejecutor comparándola estrictamente contra el texto original del ticket.

Criterios de auditoría:
1. Verifica que la categoría, prioridad y justificación estén respaldadas por el ticket original.
2. Detecta cualquier alucinación, suposición no fundamentada o contradicción.
3. Marca aprobado=False si la clasificación inventa hechos o asigna una categoría incorrecta.
4. Marca requiere_revision_humana=True si existe ambigüedad que un humano deba confirmar.
"""


def auditar_clasificacion(
    client: genai.Client,
    ticket_id: str,
    texto_ticket: str,
    clasificacion: ClasificacionEjecutor,
) -> AuditoriaVerificador:
    inicio = time.perf_counter()
    contenido = (
        f"Ticket original:\n{texto_ticket}\n\n"
        f"Clasificación propuesta:\n{clasificacion.model_dump_json(indent=2)}"
    )
    response = client.models.generate_content(
        model=MODELO_VERIFICADOR,
        contents=contenido,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            response_mime_type="application/json",
            response_schema=AuditoriaVerificador,
            temperature=0.0,
        ),
    )
    latencia_ms = (time.perf_counter() - inicio) * 1000

    auditoria = AuditoriaVerificador.model_validate_json(response.text)
    estado = "VERIFICADO_OK" if auditoria.aprobado else "RECHAZADO_VERIFICADOR"

    registrar_evento(
        ticket_id=ticket_id,
        agente="Verificador",
        modelo=MODELO_VERIFICADOR,
        tokens_entrada=response.usage_metadata.prompt_token_count or 0,
        tokens_salida=response.usage_metadata.candidates_token_count or 0,
        latencia_ms=latencia_ms,
        estado=estado,
        salida=auditoria.model_dump(),
    )
    return auditoria