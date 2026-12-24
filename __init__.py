"""Anim Mixer - Simplified animation mixing, blending, cutting & merging for Blender 5.x."""

from . import anim_core, operators, ui, workspace

_MODULES = (anim_core, workspace, operators, ui)


def register():
    for mod in _MODULES:
        mod.register()


def unregister():
    for mod in reversed(_MODULES):
        mod.unregister()
