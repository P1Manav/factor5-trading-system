"""Allow `python -m factor5 ...` execution."""
from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
