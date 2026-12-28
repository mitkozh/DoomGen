"""Settings of the docs. `sphinx-build docs docs/_build` writes them."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

project = "DoomGen"
html_title = project
html_theme = "furo"
extensions = ["myst_parser", "sphinx.ext.autodoc", "pictures"]
exclude_patterns = ["_build"]
html_static_path = ["pictures.css"]
html_css_files = ["pictures.css"]

default_role = "code"
myst_heading_anchors = 2
autodoc_member_order = "bysource"
autodoc_typehints = "description"
