# SPDX-License-Identifier: GPL-2.0-or-later

"""
Scripting layer for driving Blender from a language model.

Every design choice here is about the cost of a round trip, counted in the text
the model has to write and read:

- :class:`Session` keeps state between calls, so a call is a few lines instead of a whole script.
- Results are compact: printed output, the value of the last expression, a hard length cap.
- Errors name the valid alternatives, so a wrong guess does not cost a second attempt.
- :func:`scene`, :func:`look` and :func:`doc` replace the scripts a model would otherwise
  write to inspect the scene, see it, and find out what the API is called.
- :func:`add`, :func:`select`, :func:`material`, :func:`aim` and :func:`fcurves` replace
  set-up lines that every scene needs and that are easy to get wrong or slow.
"""

from .helpers import add, aim, doc, fcurves, look, material, scene, select
from .stage import animate, load, render, sky
from .session import Session

__all__ = (
    "Session",
    "add",
    "aim",
    "animate",
    "doc",
    "fcurves",
    "load",
    "look",
    "material",
    "render",
    "scene",
    "select",
    "sky",
)
