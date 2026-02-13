"""Entry point: `python -m ds_tool` launches GUI, `python -m ds_tool run ...` uses CLI."""

from __future__ import annotations

import sys


def main() -> None:
    # If subcommand given (e.g. "run"), use CLI
    if len(sys.argv) > 1 and not sys.argv[1].startswith("--gui"):
        from ds_tool.cli import main as cli_main

        cli_main()
        return

    # Otherwise launch GUI
    try:
        from PySide6.QtWidgets import QApplication

        from ds_tool.ui.main_window import MainWindow
    except ImportError:
        print(
            "PySide6 is not installed. Install with:  pip install ds-tool[ui]",
            file=sys.stderr,
        )
        sys.exit(1)

    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
