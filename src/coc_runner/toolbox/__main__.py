"""``python -m coc_runner.toolbox [skill]``: the toolbox over standard input and output, for a program that starts it itself."""
from __future__ import annotations

import sys

from coc_runner.toolbox.mcp import serve_lines, standard_streams
from coc_runner.toolbox.skills import skill

if __name__ == "__main__":
    seat = sys.argv[1] if len(sys.argv) > 1 else ""
    if seat:
        skill(seat)  # A wrong name ends here, with the right ones in the message.
    serve_lines(*standard_streams(), seat=seat)
