"""Enable `python -m burnscope`."""
import sys

from burnscope.cli import main

if __name__ == "__main__":
    sys.exit(main())
