"""Disclosure marks and indent shared by every expandable table (no Qt).

Kept outside ``ui.windows`` so pure modules (``legend_tree``, ``debtor_tree``)
can use them without importing the windows package, which imports the pages
that import those modules back.
"""

COLLAPSED_MARK = "▸ "
EXPANDED_MARK = "▾ "
CHILD_INDENT = "      "
