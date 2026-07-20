import pytest
from app.agent.tools import (
    build_tool_schemas,
    handle_qualify_lead,
    handle_escalate_human,
    handle_faq_lookup,
    QualifyResult,
)


def test_tool_schemas_have_three_tools():
    schemas = build_tool_schemas()
    names = [t['function']['name'] for t in schemas]
    assert set(names) == {'qualify_lead', 'escalate_human', 'faq_lookup'}


def test_qualify_lead_returns_result():
    result = handle_qualify_lead(
        full_name='Ana',
        service_interest='ia-automatizacion',
        company_size='50-100',
    )
    assert isinstance(result, QualifyResult)
    assert result.full_name == 'Ana'
    assert result.qualified is True


def test_escalate_human_records_reason():
    out = handle_escalate_human(reason='explicit_request')
    assert 'asesor' in out.lower()


def test_faq_lookup_returns_known_topic():
    out = handle_faq_lookup(topic='precios')
    assert 'no los publicamos' in out.lower() or 'depende' in out.lower()
