"""Connexion validators that classify schema mismatches as HTTP 422."""

import re

from connexion.exceptions import BadRequestProblem, ProblemException
from connexion.validators.json import JSONRequestBodyValidator
from connexion.validators.parameter import ParameterValidator
from jsonschema.exceptions import ValidationError


class RequestSchemaValidationProblem(ProblemException):
    """A parsed request that does not satisfy its OpenAPI schema."""

    def __init__(self, detail):
        super().__init__(status=422, title="Unprocessable Content", detail=detail)


def _safe_schema_detail(error):
    """Describe the failing schema rule without echoing submitted values."""
    if error.validator == "required":
        match = re.match(r"^'([^']+)' is a required property$", error.message)
        if match:
            return f"Missing required field '{match.group(1)}'."
        return "One or more required fields are missing."

    if error.validator == "additionalProperties":
        return "Request body contains properties not defined by the API."

    field = ".".join(str(part) for part in error.path)
    rule = error.validator or "schema"
    if field:
        return f"Request validation failed for '{field}' ({rule})."
    return f"Request body does not satisfy the '{rule}' constraint."


class UnprocessableJSONRequestBodyValidator(JSONRequestBodyValidator):
    """Keep malformed/empty JSON at 400; map JSON Schema failures to 422."""

    def _validate(self, body):
        if not self._nullable and body is None:
            raise BadRequestProblem("Request body must not be empty")

        try:
            return self._validator.validate(body)
        except ValidationError as error:
            raise RequestSchemaValidationProblem(
                _safe_schema_detail(error)
            ) from error


class UnprocessableParameterValidator(ParameterValidator):
    """Map declared parameter/schema mismatches to 422 without exposing values."""

    def validate_request(self, request):
        if self.strict_validation:
            extra_query_params = self.validate_query_parameter_list(
                request, security_params=self.security_query_params
            )
            if extra_query_params:
                names = ", ".join(sorted(extra_query_params))
                raise RequestSchemaValidationProblem(
                    f"Unexpected query parameter(s): {names}."
                )

        parameter_locations = (
            ("query", self.validate_query_parameter),
            ("path", self.validate_path_parameter),
            ("header", self.validate_header_parameter),
            ("cookie", self.validate_cookie_parameter),
        )
        for location, validator in parameter_locations:
            for parameter in self.parameters.get(location, []):
                validation_error = validator(parameter, request)
                if validation_error:
                    if validation_error.startswith("Missing "):
                        detail = f"Required {location} parameter '{parameter['name']}' is missing."
                    else:
                        detail = f"Invalid {location} parameter '{parameter['name']}'."
                    raise RequestSchemaValidationProblem(detail)
