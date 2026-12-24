# Anim Mixer (Blender 5.x Extension)

A simplified, **Blender 5.x-native** workspace extension for mixing, cutting, blending, masking, pose-to-pose sequencing, and baking character animations—designed with **Auto-Rig Pro 3 (`c_traj`)**, **Cascadeur**, and **Unity** workflows in mind.

> Uses Blender 5.x **Slotted Actions / Channelbags** and the built-in **Asset Browser** for pose thumbnails.

## Features

1. **One-Click `Anim Mixer` Workspace**
   - Top-bar **Anim Mixer** button opens a streamlined layout:
     - **3D Viewport** (top) with the Anim Mixer sidebar open
     - **Asset Browser** (bottom-left) set to *Current File* thumbnails
     - **NLA Editor** (bottom-right) for clips, cuts, and crossfades

2. **Pose Shelf & Pose-to-Pose Sequencer (Asset Browser Integrated)**
   - **Save Pose** captures full-body or selected-bone poses as native Blender Pose Assets (`asset_mark()` + `asset_generate_preview()`), tagged `anim_mixer_pose`.
   - Browse pose thumbnails right inside the sidebar **or** in the docked Asset Browser.
   - **Apply** or **Apply & Key** at the playhead with selectable interpolation (*Smooth / Linear / Block*).
   - Queue **`Pose A → B → C → A`** with custom frame gaps and build an interpolated Action clip in one click.

3. **Motion Mover (Empty & Jump / Dive / Swing Curves)**
   - Auto-detects **Auto-Rig Pro 3's `c_traj`** root bone (with manual override for any rig).
   - **Attach Empty Only** or **Create Arc** (*Jump Arc*, *Dive*, or *Pendulum Swing*) with a non-destructive `AnimMix_Mover` constraint and keyframed `Follow Path`.
   - Toggle instantaneously between **Path ON** and **In-Place** preview while posing.

4. **Clip Mixer (Non-Destructive NLA)**
   - Add any Action or **Import FBX** clip (e.g., from Mixamo or Cascadeur).
   - **Cut at Playhead**, **Trim In / Out**, **Reverse**, **Speed**, **Repeat**, and **Crossfade 2 Clips**.
   - **ARP 3-Aware Bone Masks** (*Upper Body*, *Lower Body*, *Arms*, *Hands*, *Head/Neck*, or *Selected Bones*) with invert toggle.
   - **Make Seamless Loop** blends the tail of an Action smoothly into its start frame.

5. **Bake & Export (Cascadeur / Unity)**
   - **Bake In-Place**: mutes `AnimMix_Mover` so world/curve travel is stripped cleanly for game-engine controllers.
   - **Bake Root Motion**: bakes Empty/Curve travel straight into `c_traj` (then mutes the helper constraint to avoid double transforms).
   - **Edit Tracks** restores the NLA stack anytime.
   - **Export FBX** (active baked Action only, no leaf bones) for Cascadeur or Unity.

## Installation (Blender 5.0+)

1. Copy or symlink this folder to your Blender extensions directory:
   ```bash
   ln -s /path/to/blender-anim-mixer ~/.config/blender/5.3/extensions/user_default/anim_mixer
   ```
2. In Blender: **Edit → Preferences → Extensions**, enable **Anim Mixer**.
3. Click **Anim Mixer** in the top bar (or open the **Anim Mixer** tab in the 3D Viewport / NLA Editor sidebar).

## Recommended Pipeline

- **Blender + Anim Mixer + ARP 3**: Build in-place cycles, save pose assets with thumbnails, block `A → B → C → A`, sketch jump/dive/swing arcs, mix/cut/mask clips.
- **Cascadeur**: Refine exported FBX with AutoPhysics, center of mass, momentum, and ballistic arcs.
- **Unity**: Import final polished FBX (In-Place or Root Motion).

## License

GPL-3.0-or-later
