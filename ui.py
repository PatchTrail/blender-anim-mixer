"""Simplified sidebar UI panels for Anim Mixer (3D View & NLA Editor)."""

from __future__ import annotations

import bpy

from . import anim_core


def _draw_mixer_ui(layout: bpy.types.UILayout, context) -> None:
    obj = anim_core.get_active_anim_object(context)
    props = context.scene.anim_mixer

    # Header / Workspace switch
    row = layout.row(align=True)
    row.operator("animmix.open_workspace", text="Anim Mixer Workspace", icon='NLA')
    row.operator("animmix.frame_all_clips", text="", icon='PREVIEW_RANGE')

    if obj is None:
        box = layout.box()
        box.label(text="Select an armature or object.", icon='INFO')
        return

    detected_root = anim_core.detect_root_bone(obj)
    effective_root = props.root_bone_override.strip() or detected_root

    # ── 1. Pose Shelf & Sequencer (Asset Browser thumbnails) ──────────────────
    if obj.type == 'ARMATURE':
        box = layout.box()
        box.label(text="1. Pose Shelf (Asset Thumbnails)", icon='POSE_HLT')
        row = box.row(align=True)
        row.prop(props, "pose_name", text="")
        row.operator("animmix.save_pose_asset", text="Save", icon='ASSET_MANAGER')

        box.prop(props, "pose_selected_only")

        poses = anim_core.get_pose_assets()
        if poses:
            # Thumbnail gallery view wired to each pose Asset's preview icon.
            box.template_icon_view(props, "active_pose", show_labels=True, scale=4.0, scale_popup=4.5)
            row = box.row(align=True)
            row.prop(props, "pose_interp", text="")
            op = row.operator("animmix.apply_pose", text="Apply", icon='IMPORT')
            op.keyframe = False
            op = row.operator("animmix.apply_pose", text="Key", icon='KEY_HLT')
            op.keyframe = True
            row.operator("animmix.seq_add_pose", text="+ Seq", icon='ADD')
        else:
            box.label(text="Save poses to build A->B->C sequences.", icon='INFO')

        # Pose-to-Pose Sequence queue
        if len(props.pose_sequence) > 0:
            seq_box = box.box()
            seq_box.label(text="Sequence (A -> B -> C):", icon='TRACKING_FORWARDS')
            for idx, step in enumerate(props.pose_sequence):
                r = seq_box.row(align=True)
                r.prop(step, "pose_action", text="")
                r.prop(step, "frame_gap", text="f")
                op = r.operator("animmix.seq_remove_pose", text="", icon='X')
                op.index = idx
            r = seq_box.row(align=True)
            r.prop(props, "pose_sequence_name", text="")
            r.prop(props, "pose_sequence_add_to_mixer", text="", icon='NLA', toggle=True)
            seq_box.operator("animmix.seq_build", text="Build Pose Sequence", icon='MOD_ARRAY')

    # ── 2. Motion Mover (Empty / Curve Arcs) ──────────────────────────────────
    if obj.type == 'ARMATURE':
        box = layout.box()
        box.label(text=f"2. Motion Mover ({effective_root or 'no root'})", icon='CURVE_PATH')
        box.prop(props, "root_bone_override", text="Root", placeholder=detected_root or "c_traj")

        row = box.row(align=True)
        row.prop(props, "arc_preset", text="")
        row.operator("animmix.create_arc_curve", text="Create Arc", icon='CURVE_BEZCURVE')

        row = box.row(align=True)
        row.prop(props, "arc_length", text="Len")
        row.prop(props, "arc_height", text="Ht")
        row.prop(props, "arc_duration", text="f")

        row = box.row(align=True)
        row.operator("animmix.attach_mover", text="Empty Only", icon='EMPTY_ARROWS')
        con = anim_core.get_mover_constraint(obj, effective_root)
        if con is not None:
            is_on = not con.mute and con.influence > 0.01
            op = row.operator(
                "animmix.toggle_mover",
                text="Path ON" if is_on else "In-Place",
                icon='HIDE_OFF' if is_on else 'HIDE_ON',
                depress=is_on,
            )
            op.enable = not is_on
            row.operator("animmix.remove_mover", text="", icon='X')

        # ARP 3 Knee / Elbow Pole Parent quick toggles
        leg_mode = anim_core.get_pole_parent_mode(obj, "c_leg_pole.l")
        arm_mode = anim_core.get_pole_parent_mode(obj, "c_arms_pole.l")
        if leg_mode or arm_mode:
            row = box.row(align=True)
            if leg_mode:
                op = row.operator(
                    "animmix.toggle_pole_parent",
                    text=f"Knees: {leg_mode.title()}",
                    icon='CONSTRAINT_BONE',
                    depress=(leg_mode == 'LOCAL'),
                )
                op.group = 'LEGS'
                op.mode = 'TOGGLE'
            if arm_mode:
                op = row.operator(
                    "animmix.toggle_pole_parent",
                    text=f"Elbows: {arm_mode.title()}",
                    icon='CONSTRAINT_BONE',
                    depress=(arm_mode == 'LOCAL'),
                )
                op.group = 'ARMS'
                op.mode = 'TOGGLE'

    # ── 3. Clip Mixer ─────────────────────────────────────────────────────────
    box = layout.box()
    box.label(text=f"3. Clip Mixer ({obj.name})", icon='ACTION')
    row = box.row(align=True)
    row.prop(props, "action_to_add", text="")
    row.operator("animmix.add_clip", text="Add", icon='ADD')

    row = box.row(align=True)
    row.prop(props, "add_at_mode", text="")
    row.prop(props, "default_blend_type", text="")

    row = box.row(align=True)
    row.operator("animmix.import_fbx_clip", text="Import FBX", icon='IMPORT')
    if obj.animation_data and obj.animation_data.action:
        row.operator("animmix.push_active_action", text="Send Active", icon='TRIA_DOWN')

    row = box.row(align=True)
    row.scale_y = 1.15
    row.operator("animmix.split_at_playhead", text="Cut", icon='SCULPTMODE_HLT')
    op = row.operator("animmix.trim_to_playhead", text="Trim In", icon='TRIA_RIGHT')
    op.side = 'START'
    op = row.operator("animmix.trim_to_playhead", text="Trim Out", icon='TRIA_LEFT')
    op.side = 'END'

    row = box.row(align=True)
    row.operator("animmix.toggle_reverse", text="Reverse", icon='LOOP_BACK')
    row.operator("animmix.delete_strip", text="Delete", icon='TRASH')

    active_pair = anim_core.get_active_strip(obj)
    if active_pair is not None:
        _, strip = active_pair
        sub = box.column(align=True)
        sub.label(text=f"Active: {strip.name} ({int(strip.frame_start)}-{int(strip.frame_end)})")
        row = sub.row(align=True)
        row.prop(strip, "scale", text="Speed")
        row.prop(strip, "repeat", text="Repeat")
        row = sub.row(align=True)
        row.prop(strip, "blend_in", text="Fade In")
        row.prop(strip, "blend_out", text="Fade Out")
        sub.prop(strip, "blend_type", text="Mode")

    row = box.row(align=True)
    row.prop(props, "blend_frames", text="Overlap")
    row.operator("animmix.crossfade_selected", text="Crossfade 2 Clips", icon='IPO_EASE_IN_OUT')

    if obj.type == 'ARMATURE':
        row = box.row(align=True)
        row.prop(props, "bone_mask_preset", text="")
        row.prop(props, "invert_mask", text="", icon='ARROW_LEFTRIGHT', toggle=True)
        box.operator("animmix.apply_bone_mask", text="Mask Active Clip", icon='BONE_DATA')

    row = box.row(align=True)
    row.prop(props, "loop_blend_frames", text="Seam")
    row.operator("animmix.make_loop", text="Make Loop", icon='FILE_REFRESH')

    # ── 4. Bake & Export (Cascadeur / Unity) ──────────────────────────────────
    box = layout.box()
    box.label(text="4. Bake & Export", icon='CHECKMARK')
    box.prop(props, "bake_name", text="Name")
    row = box.row(align=True)
    row.prop(props, "bake_range_mode", text="")
    row.prop(props, "bake_step", text="Step")
    row = box.row(align=True)
    row.prop(props, "bake_root_motion", text="Root Motion", toggle=True)
    row.prop(props, "bake_mute_nla", text="Mute Tracks", toggle=True)

    row = box.row(align=True)
    row.scale_y = 1.25
    row.operator("animmix.bake_merged", text="Merge & Bake", icon='REC')
    row.operator("animmix.unmute_tracks", text="Edit Tracks", icon='NLA')

    box.operator("animmix.export_fbx_anim", text="Export FBX (Cascadeur / Unity)", icon='EXPORT')


class ANIMMIX_PT_view3d(bpy.types.Panel):
    bl_label = "Anim Mixer"
    bl_idname = "ANIMMIX_PT_view3d"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Anim Mixer"

    def draw(self, context):
        _draw_mixer_ui(self.layout, context)


class ANIMMIX_PT_nla(bpy.types.Panel):
    bl_label = "Anim Mixer"
    bl_idname = "ANIMMIX_PT_nla"
    bl_space_type = 'NLA_EDITOR'
    bl_region_type = 'UI'
    bl_category = "Anim Mixer"

    def draw(self, context):
        _draw_mixer_ui(self.layout, context)


_CLASSES = (ANIMMIX_PT_view3d, ANIMMIX_PT_nla)


def register():
    for cls in _CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
