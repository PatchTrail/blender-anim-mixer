"""Core Blender 5.x Action (Slotted/Channelbag), Pose Asset, Motion Mover & NLA helpers."""

from __future__ import annotations

import math
import re
from typing import List, Optional, Sequence, Tuple

import bpy
from bpy_extras import anim_utils
from mathutils import Vector

# Tag applied to Actions created by Anim Mixer's Pose Shelf so they stay cleanly organized.
POSE_ASSET_TAG = "anim_mixer_pose"
MOVER_CONSTRAINT_NAME = "AnimMix_Mover"
MOVER_EMPTY_PREFIX = "AnimMix_Mover_"
MOVER_CURVE_PREFIX = "AnimMix_Arc_"

# Preferred root/trajectory bone names (Auto-Rig Pro 3 first, then common rigs).
ROOT_BONE_CANDIDATES = (
    "c_traj",
    "c_root_master.x",
    "c_root.x",
    "root",
    "root.x",
    "hips",
    "pelvis",
)

# ARP 3 + Mixamo/Rigify/Unreal-aware bone-mask keyword presets (case-insensitive substring match).
BONE_MASK_PRESETS = {
    "UPPER_BODY": (
        "spine", "chest", "torso", "rib", "shoulder", "clavicle",
        "upper_arm", "upperarm", "arm", "forearm", "elbow", "wrist",
        "hand", "finger", "thumb", "index", "middle", "ring", "pinky",
        "neck", "head", "jaw", "eye", "c_arms_pole", "c_p_neck", "c_p_spine",
    ),
    "LOWER_BODY": (
        "pelvis", "hips", "hip", "c_root_master", "c_root.x", "c_p_root",
        "thigh", "upper_leg", "upperleg", "calf", "shin", "lower_leg",
        "lowerleg", "leg", "knee", "foot", "ankle", "toe", "ball",
        "c_leg_pole", "c_stretch_leg",
    ),
    "ARMS": (
        "shoulder", "clavicle", "upper_arm", "upperarm", "arm",
        "forearm", "elbow", "wrist", "hand", "c_arms_pole",
    ),
    "HANDS": (
        "hand", "wrist", "finger", "thumb", "index", "middle", "ring", "pinky",
    ),
    "HEAD": (
        "neck", "head", "jaw", "eye", "face", "brow", "lid", "lip",
    ),
}

_POSE_BONE_RE = re.compile(r'pose\.bones\["([^"]+)"\]')


# ─────────────────────────────────────────────────────────────────────────────
# Object / Slot / Channelbag helpers (Blender 5.x native)
# ─────────────────────────────────────────────────────────────────────────────

def get_active_anim_object(context) -> Optional[bpy.types.Object]:
    """Return the active object if it can hold animation."""
    obj = context.active_object
    if obj is None:
        return None
    return obj


def detect_root_bone(obj: Optional[bpy.types.Object]) -> str:
    """Auto-detect the rig's trajectory/root bone (prefers ARP 3's c_traj)."""
    if obj is None or obj.type != 'ARMATURE' or obj.pose is None:
        return ""
    lower_map = {b.name.lower(): b.name for b in obj.pose.bones}
    for candidate in ROOT_BONE_CANDIDATES:
        if candidate in lower_map:
            return lower_map[candidate]
    return ""


def ensure_nla_ready(obj: bpy.types.Object) -> bpy.types.AnimData:
    """Ensure animation_data exists on obj."""
    return obj.animation_data_create()


def get_action_slot(action: bpy.types.Action, obj: bpy.types.Object):
    """Find the best compatible ActionSlot for obj on a Blender 5.x Slotted Action."""
    if not action or not hasattr(action, "slots") or len(action.slots) == 0:
        return None
    slot = anim_utils.action_get_first_suitable_slot(action, obj.id_type)
    if slot is not None:
        return slot
    return action.slots[0]


def ensure_channelbag(action: bpy.types.Action, obj: bpy.types.Object):
    """Ensure obj has a slot and channelbag in action, returning (slot, channelbag)."""
    slot = get_action_slot(action, obj)
    if slot is None:
        slot = action.slots.new(id_type=obj.id_type, name=obj.name)
    cbag = anim_utils.action_ensure_channelbag_for_slot(action, slot)
    return slot, cbag


def get_channelbag(action: bpy.types.Action, slot):
    """Return the ActionChannelbag for (action, slot) or None."""
    if not action or not slot:
        return None
    return anim_utils.action_get_channelbag_for_slot(action, slot)


def copy_action_for_object(action: bpy.types.Action, new_name: str) -> bpy.types.Action:
    """Duplicate an Action safely with a custom name."""
    dup = action.copy()
    dup.name = new_name
    dup.use_fake_user = True
    return dup


# ─────────────────────────────────────────────────────────────────────────────
# Pose Asset Shelf & Pose-to-Pose Sequencer (Asset Browser integrated)
# ─────────────────────────────────────────────────────────────────────────────

def _is_pose_asset(action: bpy.types.Action) -> bool:
    if action is None:
        return False
    if action.get(POSE_ASSET_TAG, False):
        return True
    if action.asset_data is not None:
        if any(t.name == POSE_ASSET_TAG for t in action.asset_data.tags):
            return True
    return False


def get_pose_assets() -> List[bpy.types.Action]:
    """Return all Actions tagged as Anim Mixer pose assets, sorted by name."""
    return sorted(
        (a for a in bpy.data.actions if _is_pose_asset(a)),
        key=lambda a: a.name.lower(),
    )


def _write_pose_bone_keys(
    cbag,
    pbone: bpy.types.PoseBone,
    frame: float,
    interpolation: str = 'BEZIER',
) -> None:
    """Write location, rotation, and scale keyframes for one PoseBone into cbag."""
    bpath = f'pose.bones["{pbone.name}"]'
    _insert_vector_keys(cbag, f"{bpath}.location", pbone.location, frame, interpolation)
    if pbone.rotation_mode == 'QUATERNION':
        _insert_vector_keys(cbag, f"{bpath}.rotation_quaternion", pbone.rotation_quaternion, frame, interpolation)
    elif pbone.rotation_mode == 'AXIS_ANGLE':
        _insert_vector_keys(cbag, f"{bpath}.rotation_axis_angle", pbone.rotation_axis_angle, frame, interpolation)
    else:
        _insert_vector_keys(cbag, f"{bpath}.rotation_euler", pbone.rotation_euler, frame, interpolation)
    _insert_vector_keys(cbag, f"{bpath}.scale", pbone.scale, frame, interpolation)


def _insert_vector_keys(cbag, data_path: str, values, frame: float, interpolation: str) -> None:
    for idx, val in enumerate(values):
        fc = cbag.fcurves.find(data_path, index=idx)
        if fc is None:
            fc = cbag.fcurves.new(data_path=data_path, index=idx)
        kp = fc.keyframe_points.insert(frame=float(frame), value=float(val))
        kp.interpolation = interpolation
        fc.update()


def save_pose_asset(
    context,
    obj: bpy.types.Object,
    pose_name: str,
    selected_only: bool = False,
    generate_preview: bool = True,
) -> Optional[bpy.types.Action]:
    """Capture the current pose of obj as a Blender Pose Asset with thumbnail preview."""
    if obj is None or obj.type != 'ARMATURE' or obj.pose is None:
        return None

    clean_name = pose_name.strip() or "Pose"
    action = bpy.data.actions.new(name=clean_name)
    action.use_fake_user = True
    action[POSE_ASSET_TAG] = True
    _, cbag = ensure_channelbag(action, obj)

    bones = list(context.selected_pose_bones or ()) if selected_only else list(obj.pose.bones)
    if not bones:
        bpy.data.actions.remove(action)
        return None

    for pbone in bones:
        _write_pose_bone_keys(cbag, pbone, frame=1.0, interpolation='CONSTANT')

    # Mark as a native Blender Asset so it shows up with thumbnails in the Asset Browser.
    action.asset_mark()
    if action.asset_data is not None:
        if not any(t.name == POSE_ASSET_TAG for t in action.asset_data.tags):
            action.asset_data.tags.new(POSE_ASSET_TAG)
        action.asset_data.description = f"Anim Mixer pose ({len(bones)} bones)"

    if generate_preview:
        try:
            action.asset_generate_preview()
        except Exception:
            # Headless environments without a GPU/UI context may skip preview generation.
            pass
    return action


def _extract_pose_values(action: bpy.types.Action, obj: bpy.types.Object) -> dict:
    """Evaluate a pose Action at its start frame into {bone_name: {prop: [vals]}}."""
    slot = get_action_slot(action, obj)
    cbag = get_channelbag(action, slot)
    if cbag is None:
        return {}

    eval_frame = float(action.frame_range[0]) if action.frame_range else 1.0
    result: dict = {}
    for fc in cbag.fcurves:
        bname = _bone_name_from_datapath(fc.data_path)
        if bname is None:
            continue
        prop = fc.data_path.rsplit(".", 1)[-1]
        if prop not in ("location", "rotation_quaternion", "rotation_euler", "rotation_axis_angle", "scale"):
            continue
        bone_entry = result.setdefault(bname, {})
        prop_vals = bone_entry.setdefault(prop, {})
        prop_vals[fc.array_index] = float(fc.evaluate(eval_frame))
    return result


def apply_pose_asset(
    context,
    obj: bpy.types.Object,
    pose_action: bpy.types.Action,
    frame: Optional[float] = None,
    keyframe: bool = False,
    interpolation: str = 'BEZIER',
    selected_only: bool = False,
) -> int:
    """Apply a pose Action onto obj.pose.bones; optionally insert keyframes."""
    if obj is None or obj.type != 'ARMATURE' or obj.pose is None or pose_action is None:
        return 0

    pose_data = _extract_pose_values(pose_action, obj)
    if not pose_data:
        return 0

    allowed = {b.name for b in (context.selected_pose_bones or ())} if selected_only else None
    target_frame = float(context.scene.frame_current if frame is None else frame)

    cbag = None
    if keyframe:
        ad = ensure_nla_ready(obj)
        if ad.action is None:
            new_act = bpy.data.actions.new(name=f"{obj.name}_PoseBlock")
            new_act.use_fake_user = True
            slot, cbag = ensure_channelbag(new_act, obj)
            ad.action = new_act
            if hasattr(ad, "action_slot"):
                ad.action_slot = slot
        else:
            slot, cbag = ensure_channelbag(ad.action, obj)

    applied = 0
    for bname, props in pose_data.items():
        if allowed is not None and bname not in allowed:
            continue
        pbone = obj.pose.bones.get(bname)
        if pbone is None:
            continue
        for prop_name, idx_map in props.items():
            vec = getattr(pbone, prop_name, None)
            if vec is None:
                continue
            for idx, val in idx_map.items():
                if idx < len(vec):
                    vec[idx] = val
        if keyframe and cbag is not None:
            _write_pose_bone_keys(cbag, pbone, frame=target_frame, interpolation=interpolation)
        applied += 1

    return applied


def build_pose_sequence_action(
    obj: bpy.types.Object,
    sequence_entries: Sequence[Tuple[bpy.types.Action, float]],
    action_name: str,
    interpolation: str = 'BEZIER',
) -> Optional[bpy.types.Action]:
    """Create a new Slotted Action interpolating through [(pose_action, frame), ...]."""
    if obj is None or obj.type != 'ARMATURE' or not sequence_entries:
        return None

    action = bpy.data.actions.new(name=action_name or "PoseSequence")
    action.use_fake_user = True
    _, cbag = ensure_channelbag(action, obj)

    keyed_any = False
    for pose_action, frame in sequence_entries:
        pose_data = _extract_pose_values(pose_action, obj)
        for bname, props in pose_data.items():
            if bname not in obj.pose.bones:
                continue
            bpath = f'pose.bones["{bname}"]'
            for prop_name, idx_map in props.items():
                data_path = f"{bpath}.{prop_name}"
                for idx, val in idx_map.items():
                    fc = cbag.fcurves.find(data_path, index=idx)
                    if fc is None:
                        fc = cbag.fcurves.new(data_path=data_path, index=idx)
                    kp = fc.keyframe_points.insert(frame=float(frame), value=float(val))
                    kp.interpolation = interpolation
                    fc.update()
                    keyed_any = True

    if not keyed_any:
        bpy.data.actions.remove(action)
        return None
    return action


# ─────────────────────────────────────────────────────────────────────────────
# Motion Mover (Empty & Curve Arcs for Jump / Dive / Swing)
# ─────────────────────────────────────────────────────────────────────────────

def get_mover_constraint(obj: bpy.types.Object, root_bone_name: str):
    if obj is None or obj.type != 'ARMATURE' or not root_bone_name:
        return None
    pbone = obj.pose.bones.get(root_bone_name)
    if pbone is None:
        return None
    return pbone.constraints.get(MOVER_CONSTRAINT_NAME)


def attach_motion_mover(
    context,
    obj: bpy.types.Object,
    root_bone_name: str = "",
) -> Tuple[Optional[bpy.types.Object], str]:
    """Create or reuse a control Empty driving the rig's root bone (c_traj by default)."""
    if obj is None or obj.type != 'ARMATURE':
        return (None, "")

    bone_name = root_bone_name or detect_root_bone(obj)
    if not bone_name or bone_name not in obj.pose.bones:
        return (None, "")

    empty_name = f"{MOVER_EMPTY_PREFIX}{obj.name}"
    mover = bpy.data.objects.get(empty_name)
    if mover is None:
        mover = bpy.data.objects.new(empty_name, None)
        mover.empty_display_type = 'ARROWS'
        mover.empty_display_size = 0.6
        context.scene.collection.objects.link(mover)

    pbone = obj.pose.bones[bone_name]
    mover.location = obj.matrix_world @ pbone.head

    con = pbone.constraints.get(MOVER_CONSTRAINT_NAME)
    if con is None:
        con = pbone.constraints.new(type='COPY_TRANSFORMS')
        con.name = MOVER_CONSTRAINT_NAME
    con.target = mover
    con.owner_space = 'WORLD'
    con.target_space = 'WORLD'
    con.influence = 1.0
    con.mute = False
    return (mover, bone_name)


def create_arc_curve(
    context,
    obj: bpy.types.Object,
    preset: str = 'JUMP',
    length: float = 4.0,
    height: float = 2.0,
    duration: int = 30,
    root_bone_name: str = "",
) -> Tuple[Optional[bpy.types.Object], Optional[bpy.types.Object], str]:
    """Create a Bezier trajectory curve (JUMP / DIVE / SWING) and attach the mover Empty."""
    mover, bone_name = attach_motion_mover(context, obj, root_bone_name=root_bone_name)
    if mover is None:
        return (None, None, "")

    curve_name = f"{MOVER_CURVE_PREFIX}{obj.name}_{preset.title()}"
    curve_data = bpy.data.curves.new(name=curve_name, type='CURVE')
    curve_data.dimensions = '3D'
    curve_data.use_path = True
    curve_data.path_duration = max(2, int(duration))

    spline = curve_data.splines.new(type='BEZIER')
    if preset == 'DIVE':
        pts = [
            Vector((0.0, 0.0, height)),
            Vector((length * 0.45, 0.0, height * 0.85)),
            Vector((length, 0.0, 0.0)),
        ]
    elif preset == 'SWING':
        pts = [
            Vector((0.0, 0.0, height)),
            Vector((length * 0.5, 0.0, 0.0)),
            Vector((length, 0.0, height * 0.9)),
        ]
    else:  # JUMP
        pts = [
            Vector((0.0, 0.0, 0.0)),
            Vector((length * 0.5, 0.0, height)),
            Vector((length, 0.0, 0.0)),
        ]

    spline.bezier_points.add(len(pts) - 1)
    for bp, co in zip(spline.bezier_points, pts):
        bp.co = co
        bp.handle_left_type = 'AUTO'
        bp.handle_right_type = 'AUTO'

    curve_obj = bpy.data.objects.new(curve_name, curve_data)
    curve_obj.location = obj.location.copy()
    context.scene.collection.objects.link(curve_obj)

    # Clear previous follow-path constraints on mover
    for c in list(mover.constraints):
        if c.type == 'FOLLOW_PATH':
            mover.constraints.remove(c)

    mover.location = (0.0, 0.0, 0.0)
    fp = mover.constraints.new(type='FOLLOW_PATH')
    fp.name = "AnimMix_FollowPath"
    fp.target = curve_obj
    fp.use_fixed_location = True
    fp.use_curve_follow = False
    fp.offset_factor = 0.0

    # Keyframe offset_factor 0.0 -> 1.0 across duration starting at current frame.
    f_start = context.scene.frame_current
    f_end = f_start + max(1, int(duration))
    fp.offset_factor = 0.0
    fp.keyframe_insert(data_path="offset_factor", frame=f_start)
    fp.offset_factor = 1.0
    fp.keyframe_insert(data_path="offset_factor", frame=f_end)

    return (mover, curve_obj, bone_name)


def set_mover_enabled(obj: bpy.types.Object, root_bone_name: str, enabled: bool) -> bool:
    """Toggle the AnimMix_Mover constraint on/off (Follow Path vs. In-Place preview)."""
    con = get_mover_constraint(obj, root_bone_name)
    if con is None:
        return False
    con.mute = not enabled
    con.influence = 1.0 if enabled else 0.0
    return True


def remove_motion_mover(obj: bpy.types.Object, root_bone_name: str) -> bool:
    """Remove the AnimMix_Mover constraint from the rig's root bone."""
    pbone = obj.pose.bones.get(root_bone_name) if (obj and obj.type == 'ARMATURE' and root_bone_name) else None
    if pbone is None:
        return False
    con = pbone.constraints.get(MOVER_CONSTRAINT_NAME)
    if con is not None:
        pbone.constraints.remove(con)
        return True
    return False


# ─────────────────────────────────────────────────────────────────────────────
# ARP 3 Pole Parent Toggle (Knees & Elbows: Global <-> Local with zero pop)
# ─────────────────────────────────────────────────────────────────────────────

ARP_POLE_GROUPS = {
    "LEGS": ("c_leg_pole.l", "c_leg_pole.r"),
    "ARMS": ("c_arms_pole.l", "c_arms_pole.r"),
    "ALL": ("c_leg_pole.l", "c_leg_pole.r", "c_arms_pole.l", "c_arms_pole.r"),
}


def get_pole_parent_mode(obj: bpy.types.Object, pole_bone_name: str) -> Optional[str]:
    """Return 'LOCAL', 'GLOBAL', 'SMART', or None for an ARP 3 pole bone."""
    if obj is None or obj.type != 'ARMATURE' or obj.pose is None:
        return None
    pb = obj.pose.bones.get(pole_bone_name)
    if pb is None:
        return None
    if "pole_parent" in pb.keys():
        val = int(round(float(pb["pole_parent"])))
        if val == 1:
            return 'LOCAL'
        if val == 2:
            return 'SMART'
        return 'GLOBAL'
    c_local = pb.constraints.get("Child Of_local")
    c_global = pb.constraints.get("Child Of_global")
    if c_local is not None and c_local.influence > 0.5:
        return 'LOCAL'
    if c_global is not None and c_global.influence > 0.5:
        return 'GLOBAL'
    return None


def set_pole_parent_mode(obj: bpy.types.Object, group: str, mode: str) -> int:
    """Switch ARP 3 knee/elbow pole bones between LOCAL (1) and GLOBAL (0) via pole_parent.

    Updates the target Child Of constraint inverse matrix so the pole stays in place
    with zero visual snap/pop when toggled.
    """
    if obj is None or obj.type != 'ARMATURE' or obj.pose is None:
        return 0
    bone_names = ARP_POLE_GROUPS.get(group, ())
    if not bone_names:
        return 0

    changed = 0
    for bname in bone_names:
        pb = obj.pose.bones.get(bname)
        if pb is None:
            continue
        c_local = pb.constraints.get("Child Of_local")
        c_global = pb.constraints.get("Child Of_global")
        if c_local is None and c_global is None and "pole_parent" not in pb.keys():
            continue

        bpy.context.view_layer.update()
        cur_arm_mat = pb.matrix.copy()

        target_con = c_local if mode == 'LOCAL' else c_global
        if target_con is not None and target_con.target == obj and target_con.subtarget in obj.pose.bones:
            sub_pb = obj.pose.bones[target_con.subtarget]
            target_con.inverse_matrix = sub_pb.bone.matrix_local.inverted()
            if (sub_pb.matrix - sub_pb.bone.matrix_local).to_translation().length > 1e-4:
                pb_rest = pb.bone.matrix_local
                target_con.inverse_matrix = sub_pb.matrix.inverted() @ cur_arm_mat @ pb_rest.inverted()

        if "pole_parent" in pb.keys():
            pb["pole_parent"] = 1 if mode == 'LOCAL' else 0
            # Keep UI/depsgraph in sync with the driven Child Of constraints.
            obj.update_tag()
        else:
            other_con = c_global if mode == 'LOCAL' else c_local
            if other_con is not None:
                other_con.influence = 0.0
            if target_con is not None:
                target_con.influence = 1.0
        changed += 1
    bpy.context.view_layer.update()
    return changed


# ─────────────────────────────────────────────────────────────────────────────
# NLA Clip Mixer helpers
# ─────────────────────────────────────────────────────────────────────────────

def get_selected_strips(obj: bpy.types.Object) -> List[Tuple[bpy.types.NlaTrack, bpy.types.NlaStrip]]:
    """Return all selected NLA strips as (track, strip) pairs, sorted by frame_start."""
    ad = obj.animation_data if obj else None
    if ad is None:
        return []
    result = []
    for track in ad.nla_tracks:
        for strip in track.strips:
            if strip.select:
                result.append((track, strip))
    result.sort(key=lambda item: (item[1].frame_start, item[0].name))
    return result


def get_active_strip(obj: bpy.types.Object) -> Optional[Tuple[bpy.types.NlaTrack, bpy.types.NlaStrip]]:
    """Return the active (track, strip) pair, or the first selected strip."""
    ad = obj.animation_data if obj else None
    if ad is None:
        return None
    for track in ad.nla_tracks:
        for strip in track.strips:
            if strip.active:
                return (track, strip)
    selected = get_selected_strips(obj)
    return selected[0] if selected else None


def get_or_create_track(
    obj: bpy.types.Object,
    name: str,
    reuse_if_free: Optional[Tuple[float, float]] = None,
) -> bpy.types.NlaTrack:
    """Get an existing track matching name if it has no overlap, else create a new one."""
    ad = ensure_nla_ready(obj)
    if reuse_if_free is not None:
        start, end = reuse_if_free
        for track in ad.nla_tracks:
            if track.name == name and not _track_overlaps(track, start, end):
                return track
    track = ad.nla_tracks.new()
    track.name = name
    return track


def _track_overlaps(track: bpy.types.NlaTrack, start: float, end: float) -> bool:
    for strip in track.strips:
        if strip.frame_end > start and strip.frame_start < end:
            return True
    return False


def add_action_strip(
    obj: bpy.types.Object,
    action: bpy.types.Action,
    start_frame: float,
    track: Optional[bpy.types.NlaTrack] = None,
    name: Optional[str] = None,
    blend_type: str = 'REPLACE',
) -> bpy.types.NlaStrip:
    """Add an Action as a new NLA strip on obj at start_frame."""
    ad = ensure_nla_ready(obj)
    if track is None:
        f_start, f_end = action.frame_range
        duration = max(1.0, float(f_end - f_start))
        track = get_or_create_track(obj, f"Mix_{action.name}", reuse_if_free=(start_frame, start_frame + duration))

    strip_name = name or action.name
    strip = track.strips.new(strip_name, int(round(start_frame)), action)
    slot = get_action_slot(action, obj)
    if slot is not None:
        strip.action_slot = slot
    strip.blend_type = blend_type
    strip.extrapolation = 'HOLD_FORWARD'
    strip.use_auto_blend = False

    for t in ad.nla_tracks:
        for s in t.strips:
            s.select = False
    strip.select = True
    return strip


def split_strip_at_frame(
    obj: bpy.types.Object,
    track: bpy.types.NlaTrack,
    strip: bpy.types.NlaStrip,
    frame: float,
) -> Optional[Tuple[bpy.types.NlaStrip, bpy.types.NlaStrip]]:
    """Split an NLA strip cleanly at frame without mutating the source Action."""
    if frame <= strip.frame_start + 0.01 or frame >= strip.frame_end - 0.01:
        return None
    if strip.action is None:
        return None

    scale = max(1e-6, strip.scale)
    action_len = max(1e-6, strip.action_frame_end - strip.action_frame_start)
    rel_frames = (frame - strip.frame_start) / scale
    action_cut = strip.action_frame_start + (rel_frames % action_len)
    if strip.use_reverse:
        action_cut = strip.action_frame_end - (rel_frames % action_len)

    orig_action_end = strip.action_frame_end
    orig_action_start = strip.action_frame_start
    orig_blend_out = strip.blend_out
    orig_blend_type = strip.blend_type
    orig_extrap = strip.extrapolation
    orig_reverse = strip.use_reverse
    orig_influence = strip.influence
    orig_use_influence = strip.use_animated_influence
    orig_slot = strip.action_slot
    orig_name = strip.name

    if orig_reverse:
        strip.action_frame_start = action_cut
    else:
        strip.action_frame_end = action_cut
    strip.blend_out = 0.0

    right_start = int(round(frame))
    target_track = track
    if _track_overlaps(track, right_start, right_start + 1):
        ad = ensure_nla_ready(obj)
        target_track = ad.nla_tracks.new()
        target_track.name = f"{track.name}_Cut"

    right_strip = target_track.strips.new(f"{orig_name}_B", right_start, strip.action)
    if orig_slot is not None:
        right_strip.action_slot = orig_slot
    if orig_reverse:
        right_strip.action_frame_start = orig_action_start
        right_strip.action_frame_end = action_cut
    else:
        right_strip.action_frame_start = action_cut
        right_strip.action_frame_end = orig_action_end
    right_strip.scale = scale
    right_strip.blend_in = 0.0
    right_strip.blend_out = orig_blend_out
    right_strip.blend_type = orig_blend_type
    right_strip.extrapolation = orig_extrap
    right_strip.use_reverse = orig_reverse
    right_strip.influence = orig_influence
    right_strip.use_animated_influence = orig_use_influence

    strip.select = True
    right_strip.select = True
    return (strip, right_strip)


def crossfade_strips(
    obj: bpy.types.Object,
    first_pair: Tuple[bpy.types.NlaTrack, bpy.types.NlaStrip],
    second_pair: Tuple[bpy.types.NlaTrack, bpy.types.NlaStrip],
    blend_frames: float,
    blend_type: str = 'REPLACE',
    auto_move_track: bool = True,
) -> None:
    """Overlap two strips by blend_frames and configure smooth crossfade blending."""
    track_a, strip_a = first_pair
    track_b, strip_b = second_pair
    if blend_frames <= 0:
        return

    if track_a == track_b and auto_move_track:
        ad = ensure_nla_ready(obj)
        new_track = ad.nla_tracks.new()
        new_track.name = f"Blend_{strip_b.name}"
        dup = new_track.strips.new(strip_b.name, int(round(strip_b.frame_start)), strip_b.action)
        dup.action_slot = strip_b.action_slot
        dup.action_frame_start = strip_b.action_frame_start
        dup.action_frame_end = strip_b.action_frame_end
        dup.scale = strip_b.scale
        dup.repeat = strip_b.repeat
        dup.use_reverse = strip_b.use_reverse
        dup.extrapolation = strip_b.extrapolation
        dup.blend_type = blend_type
        track_b.strips.remove(strip_b)
        track_b, strip_b = new_track, dup

    max_blend = max(1.0, min(strip_a.frame_end - strip_a.frame_start, strip_b.frame_end - strip_b.frame_start) * 0.9)
    overlap = min(float(blend_frames), max_blend)
    target_start = strip_a.frame_end - overlap
    delta = target_start - strip_b.frame_start
    strip_b.frame_start += delta
    strip_b.frame_end += delta

    strip_a.blend_out = overlap
    strip_a.extrapolation = 'HOLD_FORWARD'
    strip_b.blend_in = overlap
    strip_b.blend_type = blend_type
    strip_b.extrapolation = 'HOLD_FORWARD'
    strip_b.select = True


def _bone_name_from_datapath(data_path: str) -> Optional[str]:
    m = _POSE_BONE_RE.search(data_path)
    return m.group(1) if m else None


def filter_action_by_bones(
    action: bpy.types.Action,
    obj: bpy.types.Object,
    allowed_bones: set[str],
    invert: bool = False,
) -> int:
    """Remove F-Curves from action that are not in allowed_bones (or in it if invert=True)."""
    slot = get_action_slot(action, obj)
    cbag = get_channelbag(action, slot)
    if cbag is None:
        return 0

    to_remove = []
    for fc in cbag.fcurves:
        bname = _bone_name_from_datapath(fc.data_path)
        if bname is None:
            continue
        matched = bname in allowed_bones
        if (not matched and not invert) or (matched and invert):
            to_remove.append(fc)

    for fc in to_remove:
        cbag.fcurves.remove(fc)
    return len(to_remove)


def bones_for_preset(obj: bpy.types.Object, preset_key: str) -> set[str]:
    """Resolve a bone-mask preset name to actual pose bone names on obj."""
    if obj.type != 'ARMATURE' or obj.pose is None:
        return set()
    keywords = BONE_MASK_PRESETS.get(preset_key, ())
    matched = set()
    for pbone in obj.pose.bones:
        low = pbone.name.lower()
        if any(kw in low for kw in keywords):
            matched.add(pbone.name)
    return matched


def bake_nla_to_action(
    context,
    obj: bpy.types.Object,
    frame_start: int,
    frame_end: int,
    action_name: str,
    mute_nla_after: bool = True,
    step: int = 1,
    visual_keying: bool = True,
    bake_root_motion: bool = False,
    root_bone_name: str = "",
) -> Optional[bpy.types.Action]:
    """Bake the evaluated NLA animation stack on obj into a single clean Action.

    When bake_root_motion=False (In-Place), any AnimMix_Mover constraint on root_bone_name
    is temporarily muted so curve/Empty world travel is excluded cleanly.
    When bake_root_motion=True, the mover constraint stays active during baking so world
    travel is baked straight into the root bone (c_traj), then muted after bake.
    """
    ad = ensure_nla_ready(obj)
    prev_action = ad.action
    prev_use_nla = ad.use_nla

    frames = list(range(int(frame_start), int(frame_end) + 1, max(1, int(step))))
    if not frames:
        return None

    rname = root_bone_name or detect_root_bone(obj)
    mover_con = get_mover_constraint(obj, rname)
    prev_mover_mute = mover_con.mute if mover_con is not None else None
    if mover_con is not None:
        mover_con.mute = not bake_root_motion

    new_action = bpy.data.actions.new(name=action_name)
    new_action.use_fake_user = True
    new_action.slots.new(id_type=obj.id_type, name=obj.name)

    ad.use_nla = True
    bake_opts = anim_utils.BakeOptions(
        only_selected=False,
        do_pose=(obj.type == 'ARMATURE'),
        do_object=(obj.type != 'ARMATURE'),
        do_visual_keying=visual_keying,
        do_constraint_clear=False,
        do_parents_clear=False,
        do_clean=True,
        do_location=True,
        do_rotation=True,
        do_scale=True,
        do_bbone=False,
        do_custom_props=False,
    )

    baked = anim_utils.bake_action(obj, action=new_action, frames=frames, bake_options=bake_opts)
    if baked is None:
        bpy.data.actions.remove(new_action)
        ad.action = prev_action
        ad.use_nla = prev_use_nla
        if mover_con is not None and prev_mover_mute is not None:
            mover_con.mute = prev_mover_mute
        return None

    ad.action = baked
    if hasattr(ad, "action_slot"):
        baked_slot = get_action_slot(baked, obj)
        if baked_slot is not None:
            ad.action_slot = baked_slot

    if mover_con is not None:
        if bake_root_motion:
            # Travel is now baked into the root bone; mute mover to prevent double-transform.
            mover_con.mute = True
        elif prev_mover_mute is not None:
            mover_con.mute = prev_mover_mute

    if mute_nla_after:
        for track in ad.nla_tracks:
            track.mute = True
    return baked


def make_action_seamless_loop(
    action: bpy.types.Action,
    obj: bpy.types.Object,
    blend_frames: int = 8,
) -> bool:
    """Blend the last `blend_frames` of action smoothly into frame_start for looping."""
    slot = get_action_slot(action, obj)
    cbag = get_channelbag(action, slot)
    if cbag is None or len(cbag.fcurves) == 0:
        return False

    f_start, f_end = action.frame_range
    total = f_end - f_start
    if total < 2:
        return False

    span = min(float(blend_frames), total * 0.5)
    blend_start = f_end - span

    for fc in cbag.fcurves:
        start_val = fc.evaluate(f_start)
        end_val = fc.evaluate(f_end)
        diff = start_val - end_val
        if abs(diff) < 1e-6:
            continue
        for kp in fc.keyframe_points:
            t_frame = kp.co.x
            if t_frame >= blend_start:
                u = (t_frame - blend_start) / max(1e-6, span)
                w = u * u * (3.0 - 2.0 * u)
                kp.co.y += diff * w
        fc.update()
    return True


def get_nla_frame_bounds(obj: bpy.types.Object) -> Tuple[int, int]:
    """Return (min_frame_start, max_frame_end) across all unmuted NLA strips."""
    ad = obj.animation_data if obj else None
    if ad is None:
        return (1, 1)
    starts = []
    ends = []
    for track in ad.nla_tracks:
        if track.mute:
            continue
        for strip in track.strips:
            starts.append(strip.frame_start)
            ends.append(strip.frame_end)
    if not starts:
        return (1, 1)
    return (int(math.floor(min(starts))), int(math.ceil(max(ends))))


def register():
    pass


def unregister():
    pass
