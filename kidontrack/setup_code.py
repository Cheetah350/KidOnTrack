"""One definition for codes issued by DSM, the maintenance CLI and first setup."""


def valid_setup_code(value: str) -> bool:
    return 12 <= len(value) <= 128 and value.isprintable() and not any(c.isspace() for c in value)
