"""Translate the analyst form into the shared query model and link errors to inputs."""

from pydantic import ValidationError


FIELDS = (
    "kind",
    "name",
    "dob",
    "country",
    "id_value",
    "issuer",
    "gender",
    "customer_ref",
)

MESSAGES = {
    "customer_ref": "Enter a customer reference of up to 80 characters.",
    "name": "Enter a name containing at least one letter or number.",
    "kind": "Choose an individual, organisation or vessel.",
    "dob": "Enter a valid birth date as YYYY, YYYY-MM or YYYY-MM-DD.",
    "country": "Enter a recognised country name or ISO country code.",
    "issuer": "Enter a recognised issuing country name or ISO country code.",
    "gender": "Choose a gender from the list or leave it unspecified.",
    "id_value": "Enter an identifier containing letters or digits.",
}


def field_errors(exc: ValidationError, values):
    errors = {}
    for issue in exc.errors():
        field = next(iter(issue["loc"]), None)
        if field in FIELDS:
            message = MESSAGES[field]
            if issue["type"] == "string_too_long":
                message = f"Enter {issue['ctx']['max_length']} characters or fewer."
        elif field in {None, "id_kind"}:
            if "Enter a name or screen a vessel" in issue["msg"]:
                field, message = (
                    "name",
                    "Enter a name or supply an IMO number for a vessel.",
                )
            elif values.get("kind") != "Person" and (
                values.get("dob") or values.get("gender")
            ):
                field = "dob" if values.get("dob") else "gender"
                message = "Clear this field or choose Individual."
            elif values.get("issuer") and not values.get("id_value"):
                field, message = (
                    "id_value",
                    "Enter a passport or registration number for this issuing country.",
                )
            elif values.get("issuer") and values.get("kind") == "Vessel":
                field, message = "issuer", "Clear the issuing country for a vessel."
            elif values.get("kind") == "Vessel":
                field, message = (
                    "id_value",
                    "Enter a seven-digit IMO number with a valid check digit.",
                )
            else:
                field, message = "id_value", MESSAGES["id_value"]
        else:
            field, message = "name", "Submit the search using the fields on this form."
        errors[field] = message
    return {field: errors[field] for field in FIELDS if field in errors}
