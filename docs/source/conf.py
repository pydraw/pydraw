# Configuration file for the Sphinx documentation builder.
#
# This file only contains a selection of the most common options. For a full
# list see the documentation:
# https://www.sphinx-doc.org/en/master/usage/configuration.html

# -- Path setup --------------------------------------------------------------

# If extensions (or modules to document with autodoc) are in another directory,
# add these directories to sys.path here. If the directory is relative to the
# documentation root, use os.path.abspath to make it absolute, like shown here.

from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


# -- Project information -----------------------------------------------------

project = 'pydraw'
copyright = '2021–2026, Noah Coetsee'
author = 'Noah Coetsee'

# Build from the checkout even if an older version is installed locally.
setup_source = (ROOT / 'setup.py').read_text(encoding='utf-8')
version = release = re.search(r'''(?m)^\s*version\s*=\s*["']([^"']+)["']''', setup_source)[1]


# -- General configuration ---------------------------------------------------

# Add any Sphinx extension module names here, as strings. They can be
# extensions coming with Sphinx (named 'sphinx.ext.*') or your custom
# ones.
extensions = [
    'sphinx.ext.autodoc',
    'sphinx.ext.coverage',
    'sphinx.ext.napoleon'
]

# Add any paths that contain templates here, relative to this directory.
templates_path = ['_templates']

# List of patterns, relative to source directory, that match files and
# directories to ignore when looking for source files.
# This pattern also affects html_static_path and html_extra_path.
exclude_patterns = []


# -- Options for HTML output -------------------------------------------------

# The theme to use for HTML and HTML Help pages.  See the documentation for
# a list of builtin themes.
#
html_theme = 'sphinx_rtd_theme'

html_title = 'pyDraw API Reference'
html_theme_options = {
    'collapse_navigation': False,
    'navigation_depth': 3,
    'prev_next_buttons_location': 'bottom',
    'sticky_navigation': True,
    'style_external_links': True,
}

# Add any paths that contain custom static files (such as style sheets) here,
# relative to this directory. They are copied after the builtin static files,
# so a file named "default.css" will overwrite the builtin "default.css".
html_static_path = ['_static']
html_css_files = ['custom.css']

# Links used by the platform header in ``_templates/layout.html``. Keeping
# these here makes the docs usable at /api/ without coupling them to Next.js.
html_context = {
    'platform_home_url': '/',
    'platform_learn_url': '/learn',
    'platform_play_url': '/play',
    'project_github_url': 'https://github.com/pydraw/pydraw',
}
