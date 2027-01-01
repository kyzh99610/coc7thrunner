"""Every tool there is, in the order a model should see them."""
from __future__ import annotations

from coc_runner.toolbox import coc7, dnd5
from coc_runner.toolbox.tool import Toolbox

TOOLBOX = Toolbox([*coc7.TOOLS, *dnd5.TOOLS, dnd5.ROLL])
