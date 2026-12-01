"""Shared JSON-schema primitive helpers for material validation and structured prompts."""

TEXT = {'type': 'string', 'minLength': 1}
ANY = {'type': ['string', 'number', 'boolean', 'object', 'array', 'null']}


def obj(fields: dict, optional: tuple = ()) -> dict:
    return {
        'type': 'object',
        'properties': fields,
        'required': [k for k in fields if k not in optional],
        'additionalProperties': False,
    }


def array(item: dict = ANY, minimum: int = 0) -> dict:
    return {'type': 'array', 'items': item, 'minItems': minimum}


def strings(*keys: str) -> dict:
    return {key: TEXT for key in keys}
