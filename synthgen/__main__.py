import sys


def _run() -> int:
    try:
        from synthgen.cli import main

        return main()
    except KeyboardInterrupt:  # Also during imports and argument parsing; no traceback with paths.
        print("error: interrupted.", file=sys.stderr)
        return 130


sys.exit(_run())
