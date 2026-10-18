"""Compatibility entry point: TACO now requires explicit mappings and splits."""
from prepare_dataset import main

if __name__ == '__main__':
    raise SystemExit(main())
