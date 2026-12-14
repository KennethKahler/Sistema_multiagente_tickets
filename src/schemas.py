from typing import Literal, Optional
from pydantic import BaseModel, Field


class DecisionGuardian(BaseModel):
    es_valido: bool = Field(
        description="True si el ticket contiene información suficiente y clara para clasificarse; False si debe activarse la abstención."
    )
    motivo_abstencion: Optional[str] = Field(
        default=None,
        description="Razón por la cual se detiene el flujo cuando es_valido es False."
    )
    datos_faltantes: list[str] = Field(
        default_factory=list,
        description="Lista de datos específicos que se deben solicitar al usuario si el ticket está incompleto."
    )


class ClasificacionEjecutor(BaseModel):
    categoria: Literal[
        "Redes y Conectividad",
        "Hardware",
        "Software y Accesos",
        "Facturación y Cuentas",
        "Otro"
    ]
    prioridad: Literal["Baja", "Media", "Alta", "Crítica"]
    equipo_resolutor: str = Field(
        description="Área técnica encargada de resolver el ticket."
    )
    justificacion: str = Field(
        description="Explicación breve basada únicamente en los hechos del ticket."
    )


class AuditoriaVerificador(BaseModel):
    aprobado: bool = Field(
        description="True si la clasificación es coherente con el ticket original y no inventa datos."
    )
    requiere_revision_humana: bool = Field(
        description="True si existe ambigüedad residual que amerita intervención manual."
    )
    observaciones: str = Field(
        description="Resultado de la auditoría sobre la clasificación propuesta."
    )