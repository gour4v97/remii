"""Compatibility shim — Voice Trans and Remi are now unified in remi.py."""
import sys

from remi import main

if __name__ == "__main__":
    sys.exit(main())
