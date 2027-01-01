"""Allow ``python -m roman_urdu_captions``."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
