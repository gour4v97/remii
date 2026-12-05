"""Compatibility shim — Voice Trans and Remii are now unified in remii.py."""
import sys

from remii import main

if __name__ == "__main__":
    sys.exit(main())
