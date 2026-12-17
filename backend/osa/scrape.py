"""CLI: uv run python -m osa.scrape [--only a,b] [--limit N] [--delay S]"""
import sys
from .scrapers.run import main

if __name__ == "__main__":
    main(sys.argv[1:])
