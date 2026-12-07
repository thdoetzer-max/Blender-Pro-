# SPDX-License-Identifier: GPL-2.0-or-later

"""
Registers the ``ai`` command, see the ``bl_ai`` module::

   blender --factory-startup --command ai help
"""

import bpy

_handle = None


def _main(argv):
    # Imported on demand so regular startup pays nothing for it.
    from bl_ai.server import main
    return main(argv)


def register():
    global _handle
    _handle = bpy.utils.register_cli_command("ai", _main)


def unregister():
    global _handle
    if _handle is not None:
        bpy.utils.unregister_cli_command(_handle)
        _handle = None
