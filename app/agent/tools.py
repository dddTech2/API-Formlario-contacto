from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal


QualifyService = Literal[
    'software-gestion',
    'ia-automatizacion',
    'analitica-datos',
    'cloud-comunicaciones',
    'desarrollo-web-seo',
]

EscalateReason = Literal[
    'complex_technical',
    'explicit_request',
    'stuck',
    'complaint',
]

FaqTopic = Literal[
    'servicios', 'precios', 'tiempo_implementacion',
    'ubicacion', 'contacto', 'horario',
]


@dataclass
class QualifyResult:
    full_name: str
    service_interest: str
    company_size: str | None
    qualified: bool = True


FAQ_CONTENT: dict[str, str] = {
    'servicios': 'N&O ofrece: software de gestión a medida, IA y automatización, '
                 'analítica de datos, cloud/comunicaciones, y desarrollo web/SEO.',
    'precios': 'Los precios dependen del alcance del proyecto. Por eso no los publicamos. '
               'Te derivaremos con un asesor para una cotización a tu medida.',
    'tiempo_implementacion': 'Una implementación típica toma entre 4 y 12 semanas '
                              'según el alcance del proyecto.',
    'ubicacion': 'N&O Holding está en Colombia y atiende a clientes en toda LATAM.',
    'contacto': 'Puedes escribirnos aquí mismo o escribir a comercial@nyoholding.com.',
    'horario': 'Atención humana: lunes a viernes, 8:00–18:00 hora de Colombia (GMT-5).',
}


def build_tool_schemas() -> list[dict]:
    services = [
        'software-gestion', 'ia-automatizacion', 'analitica-datos',
        'cloud-comunicaciones', 'desarrollo-web-seo',
    ]
    return [
        {
            'type': 'function',
            'function': {
                'name': 'qualify_lead',
                'description': 'Marca al contacto como lead cualificado tras obtener nombre, servicio y tamaño.',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'full_name': {'type': 'string'},
                        'service_interest': {'type': 'string', 'enum': services},
                        'company_size': {'type': 'string'},
                    },
                    'required': ['full_name', 'service_interest'],
                },
            },
        },
        {
            'type': 'function',
            'function': {
                'name': 'escalate_human',
                'description': 'Escala la conversación a un asesor humano.',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'reason': {
                            'type': 'string',
                            'enum': ['complex_technical', 'explicit_request', 'stuck', 'complaint'],
                        },
                    },
                    'required': ['reason'],
                },
            },
        },
        {
            'type': 'function',
            'function': {
                'name': 'faq_lookup',
                'description': 'Recupera información específica de la KB de N&O.',
                'parameters': {
                    'type': 'object',
                    'properties': {
                        'topic': {
                            'type': 'string',
                            'enum': list(FAQ_CONTENT.keys()),
                        },
                    },
                    'required': ['topic'],
                },
            },
        },
    ]


def handle_qualify_lead(
    full_name: str,
    service_interest: str,
    company_size: str | None = None,
) -> QualifyResult:
    return QualifyResult(
        full_name=full_name,
        service_interest=service_interest,
        company_size=company_size,
        qualified=True,
    )


def handle_escalate_human(reason: str) -> str:
    return f'Notificando a un asesor. Motivo: {reason}.'


def handle_faq_lookup(topic: str) -> str:
    return FAQ_CONTENT.get(topic, 'No tengo información sobre ese tema.')
