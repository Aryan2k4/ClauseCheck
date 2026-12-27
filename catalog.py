"""Lesson 1. Pick the latest trustworthy version of each campus rule."""


def clean_rule(row):
    """Return a fresh, checked record. Do not change the original slip."""
    if not isinstance(row, dict):
        raise ValueError("each rule must be a dictionary")

    clean: dict[str, str | int] = {}
    for field in ("source", "section", "text"):
        value = row.get(field)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{field} must be nonblank text")
        clean[field] = value.strip()

    version = row.get("version")
    # True behaves like the integer 1 in Python. It is not a revision number.
    if type(version) is not int or version < 1:
        raise ValueError("version must be a positive integer")
    clean["version"] = version
    return clean


def build_catalog(rows):
    """Return the current rules and one decision per input, or reject the batch."""
    current: dict[tuple[str, str], dict] = {}
    seen_text: dict[tuple[str, str, int], str] = {}
    decisions = []

    for number, row in enumerate(rows, start=1):
        try:
            rule = clean_rule(row)
        except ValueError as error:
            raise ValueError(f"Row {number}: {error}") from error

        source = rule["source"]
        section = rule["section"]
        version = rule["version"]
        key = (source, section)
        revision = (source, section, version)

        # The same revision must always say the same thing.
        if revision in seen_text:
            if seen_text[revision] != rule["text"]:
                raise ValueError(f"Row {number}: conflicting text for {revision}")
            decisions.append("SKIP DUPLICATE")
            continue
        seen_text[revision] = rule["text"]

        # Here we compare versions of ONE rule, never different rules.
        previous = current.get(key)
        if previous is None:
            current[key] = rule
            decisions.append("ADD")
        elif version > previous["version"]:
            current[key] = rule
            decisions.append("REPLACE")
        else:
            decisions.append("SKIP OLDER")

    return current, decisions


def lookup(current, source, section):
    """Look up an exact heading, with its evidence. No language model is used."""
    key = (source.strip(), section.strip())
    rule = current.get(key)
    if rule is None:
        return None
    citation = f"{rule['source']}, {rule['section']}, revision {rule['version']}"
    return f"{rule['text']} [{citation}]"
