"""Run a search or render a report using the research package."""

from research.cli import main, render

__all__ = ["main", "render"]

if __name__ == "__main__":
    main()
