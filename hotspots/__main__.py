import sys


def _run() -> int:
    try:
        from .cli import main

        return main()
    except KeyboardInterrupt:
        if "--debug" in sys.argv[1:]:
            raise
        print("error: interrupted", file=sys.stderr)
        return 130


raise SystemExit(_run())
