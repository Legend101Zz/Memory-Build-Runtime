"""Compatibility entry point for the v2 CLI adapter."""

from mbr.adapters.cli.app import app


def main() -> None:
    app()


if __name__ == "__main__":
    main()
