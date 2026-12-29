"""Minimal JSON schema validation used by fixture tests."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any


@dataclass(frozen=True)
class ValidationError:
    path: str
    message: str


def validate(instance: Any, schema: dict[str, Any]) -> list[ValidationError]:
    errors: list[ValidationError] = []
    _validate_value(instance, schema, "$", errors)
    return errors


def _validate_value(value: Any, schema: dict[str, Any], path: str, errors: list[ValidationError]) -> None:
    one_of = schema.get("oneOf")
    if isinstance(one_of, list):
        matches = sum(
            1
            for subschema in one_of
            if isinstance(subschema, dict) and not validate(value, subschema)
        )
        if matches != 1:
            errors.append(ValidationError(path, f"expected exactly one oneOf match, found {matches}"))
        return

    all_of = schema.get("allOf")
    if isinstance(all_of, list):
        for subschema in all_of:
            if isinstance(subschema, dict):
                _validate_value(value, subschema, path, errors)

    conditional = schema.get("if")
    if isinstance(conditional, dict):
        branch = schema.get("then") if not validate(value, conditional) else schema.get("else")
        if isinstance(branch, dict):
            _validate_value(value, branch, path, errors)

    negated_schema = schema.get("not")
    if isinstance(negated_schema, dict) and not validate(value, negated_schema):
        errors.append(ValidationError(path, "matched forbidden schema"))

    if "const" in schema and value != schema["const"]:
        errors.append(ValidationError(path, f"expected const {schema['const']!r}"))

    if "enum" in schema and value not in schema["enum"]:
        errors.append(ValidationError(path, f"expected one of {schema['enum']!r}"))

    expected_type = schema.get("type")
    if expected_type is not None and not _matches_type(value, expected_type):
        errors.append(ValidationError(path, f"expected type {expected_type!r}"))
        return

    if isinstance(value, str):
        min_length = schema.get("minLength")
        if isinstance(min_length, int) and len(value) < min_length:
            errors.append(ValidationError(path, f"expected length >= {min_length}"))
        max_length = schema.get("maxLength")
        if isinstance(max_length, int) and len(value) > max_length:
            errors.append(ValidationError(path, f"expected length <= {max_length}"))
        pattern = schema.get("pattern")
        if isinstance(pattern, str) and re.search(pattern, value) is None:
            errors.append(ValidationError(path, f"expected pattern {pattern!r}"))

    if isinstance(value, int) and not isinstance(value, bool):
        minimum = schema.get("minimum")
        maximum = schema.get("maximum")
        if isinstance(minimum, (int, float)) and value < minimum:
            errors.append(ValidationError(path, f"expected value >= {minimum}"))
        if isinstance(maximum, (int, float)) and value > maximum:
            errors.append(ValidationError(path, f"expected value <= {maximum}"))

    if isinstance(value, list):
        min_items = schema.get("minItems")
        if isinstance(min_items, int) and len(value) < min_items:
            errors.append(ValidationError(path, f"expected at least {min_items} items"))
        max_items = schema.get("maxItems")
        if isinstance(max_items, int) and len(value) > max_items:
            errors.append(ValidationError(path, f"expected at most {max_items} items"))
        if schema.get("uniqueItems") is True:
            for index, item in enumerate(value):
                if any(item == previous for previous in value[:index]):
                    errors.append(ValidationError(f"{path}[{index}]", "expected unique items"))
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for index, item in enumerate(value):
                _validate_value(item, item_schema, f"{path}[{index}]", errors)

    if isinstance(value, dict):
        required = schema.get("required", [])
        if isinstance(required, list):
            for key in required:
                if key not in value:
                    errors.append(ValidationError(f"{path}.{key}", "missing required property"))

        properties = schema.get("properties", {})
        if isinstance(properties, dict):
            for key, property_schema in properties.items():
                if key in value and isinstance(property_schema, dict):
                    _validate_value(value[key], property_schema, f"{path}.{key}", errors)

            if schema.get("additionalProperties") is False:
                extra_keys = sorted(set(value) - set(properties))
                for key in extra_keys:
                    errors.append(ValidationError(f"{path}.{key}", "unexpected property"))


def _matches_type(value: Any, expected_type: str | list[str]) -> bool:
    if isinstance(expected_type, list):
        return any(_matches_type(value, item) for item in expected_type)

    if expected_type == "object":
        return isinstance(value, dict)
    if expected_type == "array":
        return isinstance(value, list)
    if expected_type == "string":
        return isinstance(value, str)
    if expected_type == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected_type == "number":
        return (isinstance(value, (int, float)) and not isinstance(value, bool))
    if expected_type == "boolean":
        return isinstance(value, bool)
    if expected_type == "null":
        return value is None
    return False
