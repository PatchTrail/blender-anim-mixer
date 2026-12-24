"""Workspace creation and activation for Anim Mixer (3D View + Asset Browser + NLA)."""

from __future__ import annotations

import bpy

WORKSPACE_NAME = "Anim Mixer"


def _find_area(screen: bpy.types.Screen, area_type: str):
    for area in screen.areas:
        if area.type == area_type:
            return area
    return None


def _configure_asset_browser(area: bpy.types.Area) -> None:
    """Switch a File Browser area into Asset Browser mode showing Current File assets."""
    area.ui_type = 'ASSETS'
    for space in area.spaces:
        if space.type == 'FILE_BROWSER' and hasattr(space, "params"):
            params = space.params
            if hasattr(params, "asset_library_reference"):
                try:
                    params.asset_library_reference = 'LOCAL'
                except TypeError:
                    pass
            if hasattr(params, "use_filter_asset_only"):
                params.use_filter_asset_only = True
            if hasattr(params, "display_type"):
                try:
                    params.display_type = 'THUMBNAIL'
                except TypeError:
                    pass


def _open_mixer_sidebar(view_area: bpy.types.Area) -> None:
    """Ensure the 3D Viewport N-panel is visible so Anim Mixer controls are right there."""
    for space in view_area.spaces:
        if space.type == 'VIEW_3D':
            space.show_region_ui = True
            break


def _ensure_anim_mixer_layout(window: bpy.types.Window) -> bool:
    """Configure screen into: 3D View (top), Asset Browser (bottom-left), NLA (bottom-right)."""
    screen = window.screen
    view_area = _find_area(screen, 'VIEW_3D')
    nla_area = _find_area(screen, 'NLA_EDITOR')
    if view_area is not None and nla_area is not None:
        _open_mixer_sidebar(view_area)
        return True

    largest = max(screen.areas, key=lambda a: a.width * a.height)
    largest.type = 'VIEW_3D'

    try:
        with bpy.context.temp_override(window=window, screen=screen, area=largest):
            bpy.ops.screen.area_split(direction='HORIZONTAL', factor=0.40)
    except RuntimeError:
        _open_mixer_sidebar(largest)
        return False

    split_candidates = sorted(
        (a for a in screen.areas if a.type == 'VIEW_3D'),
        key=lambda a: a.y,
    )
    if len(split_candidates) >= 2:
        bottom = split_candidates[0]
        top = split_candidates[-1]
        bottom.type = 'NLA_EDITOR'
        _open_mixer_sidebar(top)

        # Split bottom row into Asset Browser (pose thumbnails) on left + NLA on right.
        try:
            with bpy.context.temp_override(window=window, screen=screen, area=bottom):
                bpy.ops.screen.area_split(direction='VERTICAL', factor=0.35)
        except RuntimeError:
            return True

        nla_candidates = sorted(
            (a for a in screen.areas if a.type == 'NLA_EDITOR'),
            key=lambda a: a.x,
        )
        if len(nla_candidates) >= 2:
            left_bottom = nla_candidates[0]
            left_bottom.type = 'FILE_BROWSER'
            _configure_asset_browser(left_bottom)
        return True

    _open_mixer_sidebar(largest)
    return True


def open_or_create_workspace(context) -> bpy.types.WorkSpace:
    """Switch to the 'Anim Mixer' workspace, creating it if it doesn't exist yet."""
    ws = bpy.data.workspaces.get(WORKSPACE_NAME)
    if ws is not None:
        context.window.workspace = ws
        _ensure_anim_mixer_layout(context.window)
        return ws

    bpy.ops.workspace.duplicate()
    new_ws = context.window.workspace
    new_ws.name = WORKSPACE_NAME
    _ensure_anim_mixer_layout(context.window)
    return new_ws


class ANIMMIX_OT_open_workspace(bpy.types.Operator):
    bl_idname = "animmix.open_workspace"
    bl_label = "Open Anim Mixer Workspace"
    bl_description = "Create or switch to the simplified Anim Mixer workspace (3D View + Pose Asset Browser + NLA)"

    def execute(self, context):
        ws = open_or_create_workspace(context)
        self.report({'INFO'}, f"Switched to '{ws.name}' workspace")
        return {'FINISHED'}


def _draw_topbar_button(self, context):
    ws = context.workspace
    is_active = ws is not None and ws.name == WORKSPACE_NAME
    row = self.layout.row(align=True)
    row.operator(
        ANIMMIX_OT_open_workspace.bl_idname,
        text="Anim Mixer",
        icon='NLA' if not is_active else 'CHECKMARK',
        depress=is_active,
    )


_CLASSES = (ANIMMIX_OT_open_workspace,)


def register():
    for cls in _CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.TOPBAR_MT_editor_menus.append(_draw_topbar_button)


def unregister():
    bpy.types.TOPBAR_MT_editor_menus.remove(_draw_topbar_button)
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
