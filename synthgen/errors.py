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


def is_nuclide_name(value: object) -> bool:
    return isinstance(value, str) and NUCLIDE_PATTERN.fullmatch(value) is not None
