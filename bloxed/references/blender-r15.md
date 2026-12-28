# Blender R15 Characters, Animation, And Roblox Export

Use this guide when modeling, rigging, animating, or exporting Roblox R15 characters and custom rigs from Blender. For general texture/image intake and upload safety, see [asset production](asset-pipeline.md). For look-dev of props and effects against Roblox limits, see [Three.js mockups](threejs-mockups.md).

## Start From An Authentic R15 Foundation

Never freehand-sculpt R15 proportions from scratch. Start from a verified blocky Roblox R15 base rig (such as MrXen0 R15 v1.1 at exact 2-stud torso, 1-stud limb, and 5-stud total height proportions) and keep its 15 native body meshes, bone hierarchy, rest-pose transforms, constraints, drivers, and `RigAttachment` frames intact.

- **Mount extras cleanly**: Parent helmets, layered tailoring, armor, and weapons to bone-parented mount empties (preserving tail-frame rest-space transforms) rather than altering native bone pivots or merging extra geometry into the 15 stock body meshes. When replacing a head with a full helmet, hide the native `Head` mesh (`hide_viewport` / `hide_render`) instead of deleting it or moving the `Head` bone.
- **Keep headless runs deterministic**: Disable optional bundled rig UI autorun scripts (`for txt in bpy.data.texts: txt.use_module = False`) and avoid external library links in saved handoff `.blend` files.
- **Verify source parity**: Before animating or exporting, assert that the saved rig matches the unmodified base rig across all 15 part topologies, bone rest matrices, constraints, drivers, and matched `RigAttachment` pairs, and test posing IK/FK controls to confirm zero drift between attached meshes and their parent bones.

## Choose The Right Rig Tier

| Tier | When to use | Structure |
|---|---|---|
| Standard blocky R15 | Humanoids, players, and humanoid hybrids | Exact blocky R15 proportions (`BodyTypeScale = 0`), 15 native `MeshPart` body parts, standard `Motor6D` joints, and modular accessories on standard R15 attachments |
| R15 + extra appendages | Multi-limbed bosses, winged/tailed humanoids, mechanical arms, or articulated coats | Standard R15 core for locomotion and animation compatibility, plus extra `MeshPart` or skinned `Bone` chains parented to the appropriate R15 bone |
| Full custom skinned mesh | Non-humanoid creatures, quadrupeds, or monsters that do not map to R15 anatomy | Custom `MeshPart` hierarchy with skinned `Bone` armature and bespoke animation tracks |

## Scripting Animations On Complex Blender R15 Rigs

Complex Blender R15 control rigs rely on custom-property drivers to blend between IK and FK chains. Scripting poses against them has sharp traps:

- **Never call `arm.animation_data_clear()`**: It destroys every armature driver along with the action, breaking IK/FK switches and silently pinning limbs in their previous mode. Always clear only the action, tag the armature, update the view layer, and verify driver-driven constraint influences:
  ```python
  if arm.animation_data:
      arm.animation_data.action = None
  arm.update_tag()
  bpy.context.view_layer.update()
  ```
- **Match each bone's `rotation_mode` before keyframing**: Control bones on R15 rigs often mix `XYZ` Euler and `QUATERNION` modes. Inspect `pb.rotation_mode` and keyframe the matching channel (`rotation_euler` vs `rotation_quaternion`); inserting the wrong channel silently drops every rotation keyframe on that bone.
- **Keyframe rig mode properties at frame 0**: Insert keyframes at frame 0 for IK/FK switch custom properties (e.g. `ARM_IK_FK.L/R`, `LEG_IK_FK.L/R`, `HEAD_FOLLOW` on the `PROPERTIES` bone) so reopening the saved `.blend` reproduces identical playback and constraints.
- **Pair IK legs with FK arms for combat**: Use IK legs for grounded, slip-free foot plants and FK arms for wide combat arcs and overhead swings. Across every frame, verify planted foot/shoe clearance (`min_z >= 0` against the ground plane) and verify weapon/blade/prop clearance against both the floor and the character's torso and head.
- **Save a real baked Action and review draft poses first**: Always save a real baked Blender Action inside a dedicated `.blend` alongside preview renders so poses remain inspectable and editable. Render and visually check low-sample draft key poses (front, 3/4, windup, apex, contact/impact, recovery) before rendering full sequences.

## Shader And Geometry Parity For Motion And Export

- **Bake rest-space coordinates for procedural shaders**: Procedural garment detail, creases, or wear driven by world/object `Geometry -> Position` will swim across limbs during animation. Before posing, bake rest-pose world positions into a mesh point attribute (e.g. `rest_fabric`, `FLOAT_VECTOR` on the `POINT` domain) and replace `ShaderNodeNewGeometry` (`Position`) with `ShaderNodeAttribute` in the shader node group so surface marks move rigidly with each limb.
- **Keep blood, gore, and spatter on an isolated toggle**: Put any blood, gore, or spatter overlay behind a single shader/visibility control (for example, a `Spatter` factor) and set it to `0` for clean, dry surfaces before baking textures or exporting anything for Roblox. Uploaded meshes and textures must comply with Roblox Community Standards—keep blood and impact splashes strictly runtime VFX, and follow [upload and load checks](asset-pipeline.md#upload-and-load-checks) before any cloud upload.

## FBX-To-Roblox Handoff

1. **Bake animation onto the 15 R15 deform bones**: Bake the control-rig motion to the 15 R15 deform/`Motor6D` bones (plus any tier-2 appendage bones) and export `.fbx` with deform bones only—exclude helper, IK, FK, pole, and `MCH_*` control bones so Roblox Studio imports a clean skeleton and `KeyframeSequence`.
2. **Preserve scale, facing, and attachment frames**: Confirm Roblox stud scale (5-stud R15 height) and forward orientation on Studio import. Keep modular helmets, armor, and weapons aligned to standard R15 `Attachment` frames (`RigAttachment`, hat/grip/forearm mounts) so runtime equipment swaps cleanly via `RigidConstraint` or `Motor6D` without drifting or fighting the rig.
3. **Translate Cycles VFX to Roblox-native runtime effects**: Swept Cycles slash ribbons, spark cone meshes, shockwave tori, and impact flash lights are local look-dev and timing references only—never bake temporary VFX meshes into the exported character. Rebuild them in Roblox with `Beam`, `Trail`, `ParticleEmitter`, and `PointLight` (using [Three.js mockups](threejs-mockups.md) when tuning visual parity against Roblox limits).
4. **Drive damage on the server, not from animation frames**: Use animation markers for presentation cues only (VFX, SFX, hit-stop) and bind actual combat hits to server-validated windows and spatial queries per [combat contact and fast objects](game-feel.md#combat-contact-and-fast-objects).

## Verification

- **Source rig parity**: Confirm 15 native parts, intact rest bone matrices, active drivers, and matched `RigAttachment` pairs before authoring animations.
- **Animation sanity**: Confirm driver influences match intended IK/FK modes, every keyed control bone matches its `rotation_mode`, `min_shoe_z >= 0` on planted frames, and blades/props clear both floor and body at windup, apex, and impact.
- **Clean export gate**: Confirm spatter/blood toggles are `0`, procedural textures are baked cleanly without world-space swimming, and no reference sheets or third-party captures are uploaded.
- **In-Studio verification**: Import the clean `.fbx` into Studio, inspect scale, pivots, attachments, and playback from the [five views](visual-diagnostics.md#five-views), and check foot contact and prop tracking in motion.

## Current Sources

- [Avatar specifications](https://create.roblox.com/docs/art/characters/specifications) and [R15 rigging](https://create.roblox.com/docs/art/characters/rigging): R15 hierarchy, attachments, and proportions.
- [Mesh specifications](https://create.roblox.com/docs/art/modeling/specifications) and [3D Importer](https://create.roblox.com/docs/studio/importer): FBX export settings, bone limits, and Studio import validation.
- [Animation Editor](https://create.roblox.com/docs/animation/editor) and [KeyframeSequence](https://create.roblox.com/docs/reference/engine/classes/KeyframeSequence): importing baked FBX animations and marker events.
