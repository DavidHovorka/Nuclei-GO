"""Error type for invalid input."""

import re

# Nuclide names such as Cs-137, Co-60 or Tc-99m. Names end up in output file names,
# so anything else (path separators, dots) is rejected.
NUCLIDE_PATTERN = re.compile(r"[A-Z][a-z]?-[0-9]{1,3}m?")


class SynthgenError(ValueError):
    """Invalid input or configuration.

    Messages are written by this package and never contain input values,
    coordinates, file names or file contents, so they are safe to show.
    """


# Candidate nuclides named by the assignment. Only these names may appear in messages;
# any other name came from user input and is reported as a count.
KNOWN_NUCLIDES = ("Co-57", "Co-60", "Cs-137", "Ir-192")


def is_nuclide_name(value: object) -> bool:
    return isinstance(value, str) and NUCLIDE_PATTERN.fullmatch(value) is not None


def describe_nuclides(names) -> str:
    """List known candidate nuclides by name and count any others."""
    items = list(names)
    known = [n for n in items if n in KNOWN_NUCLIDES]
    others = len(items) - len(known)
    parts = known + ([f"{others} other nuclide(s)"] if others else [])
    return ", ".join(parts) if parts else "no nuclides"
