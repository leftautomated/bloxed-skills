# Blender R15 Characters, Animation, And Roblox Export

Use this guide when modeling, rigging, animating, or exporting Roblox R15 characters and custom rigs from Blender. For general texture/image intake and upload safety, see [asset production](asset-pipeline.md). For look-dev of props and effects against Roblox limits, see [Three.js mockups](threejs-mockups.md).

## Start From An Authentic R15 Foundation

For equipment, obtain the actual target wearer first. A lab block mannequin, a platform avatar and an experience-specific rig can all have 15 body parts and different dimensions. Record the supported bodies, scale range, axes, rest transforms, native meshes, constraints, drivers and paired `RigAttachment` frames. Keep an unmodified copy for comparison. If designing a replacement body, follow [character body specifications](https://create.roblox.com/docs/avatar/character-bodies/specifications) for the intended use.

- **Mount extras cleanly**: Parent helmets, layered tailoring, armor, and weapons to bone-parented mount empties (preserving tail-frame rest-space transforms) rather than altering native bone pivots or merging extra geometry into the 15 stock body meshes. When replacing a head with a full helmet, hide the native `Head` mesh (`hide_viewport` / `hide_render`) instead of deleting it or moving the `Head` bone.
- **Keep headless runs deterministic**: Disable optional bundled rig UI autorun scripts (`for txt in bpy.data.texts: txt.use_module = False`) and avoid external library links in saved handoff `.blend` files.
- **Verify source parity**: Before animating or exporting, assert that the saved rig matches the unmodified base rig across all 15 part topologies, bone rest matrices, constraints, drivers, and matched `RigAttachment` pairs, and test posing IK/FK controls to confirm zero drift between attached meshes and their parent bones.

## Choose The Right Rig Tier

| Tier | When to use | Structure |
|---|---|---|
| Standard blocky R15 | Humanoids, players, and humanoid hybrids | 15 native body parts, the target rig’s actual joints, and modular accessories on appropriate attachments |
| R15 + extra appendages | Multi-limbed bosses, winged/tailed humanoids, mechanical arms, or articulated coats | Standard R15 core for locomotion and animation compatibility, plus extra `MeshPart` or skinned `Bone` chains parented to the appropriate R15 bone |
| Full custom skinned mesh | Non-humanoid creatures, quadrupeds, or monsters that do not map to R15 anatomy | Custom `MeshPart` hierarchy with skinned `Bone` armature and bespoke animation tracks |

## Build wearable hard armor

1. **Prove the fit before detailing.** Show the wearer alone, one closed shell, then the same shell open. Compare outer spans to the wearer along each aligned axis in the same units. A smaller span rules out complete enclosure on that axis. A larger span can hide clipping around the inner rim. Cut a section through the tight spot and inspect the inside surface and padding. For partial plates check only the intended coverage.
2. **Give each rigid piece one parent.** Keep soft material at joints. Separate upper arm, forearm and hand plates so the elbow and wrist remain free. Split rigid panels at real moving seams. Seat the helmet on the head and move the faceplate relative to the helmet. Give the mask enough outward travel to clear the nose before rotating it up. Keep dimensions fixed through opening and closing. Reserve skin weights across multiple bones for flexible material.
3. **Choose the Studio path.** For a static rigid accessory use the [Accessory Fitting Tool](https://create.roblox.com/docs/avatar/accessory-fitting-tool) to try bodies, other accessories and animations. For game equipment fit each segment separately using a dedicated mount. Use one animated joint per independently moving subassembly and avoid a second weld across that same hinge. A Blender parent or fitting preview alone does not implement an equip action.
4. **Check actual joints.** Upgraded R15 avatars use [AnimationConstraint](https://create.roblox.com/docs/reference/engine/classes/AnimationConstraint). Saved rigs can use [Motor6D](https://create.roblox.com/docs/reference/engine/classes/Motor6D). Inspect the instance class, preserve the avatar’s rig attachments and drive pose offsets through `Transform` where appropriate. Keep equipment pivots separate.
5. **Exercise the transitions.** Check intermediate frames of a neck turn, overhead reach, deep elbow bend, crouch and the signature move from the gameplay camera. Watch for drifting seams, buried emitters and plates passing through the wearer. Interrupt a close, swap gear twice, unequip and respawn. Restore the original visibility of body parts, hair, decals and accessories. Remove only the equipment’s own effects. Check the remote player's view.

### Walkthroughs

- Roblox Creators, [custom R15](https://www.youtube.com/watch?v=FR1RiVpoMeM&t=2217s) covers setup and export at 36:57, [import](https://www.youtube.com/watch?v=FR1RiVpoMeM&t=3013s) at 50:13 and [testing](https://www.youtube.com/watch?v=FR1RiVpoMeM&t=3840s) at 1:04:00.
- Roblox Creators, [rigid accessory](https://www.youtube.com/watch?v=Eed29gV0hLA&t=500s) covers export at 8:20, conversion at 9:05 and [fit testing](https://www.youtube.com/watch?v=Eed29gV0hLA&t=609s) at 10:09. Stop before upload for local work.
- [Joshy’s advanced rig walkthrough](https://www.youtube.com/watch?v=nmJtH4a5xPQ&t=525s) covers limb separation and attachment parenting for an articulated hand. Use this path when the fingers need independent motion.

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

1. **Bake control motion** onto the target deform skeleton, including any intended extra chains. Exclude IK, FK, pole and mechanism controls from the delivery skeleton. Keep an editable source. Check the imported track targets and hierarchy in Studio.
2. **Preserve scale, facing and attachments.** Compare the imported dimensions, axes and attachment frames with the recorded wearer. Verify each mounted item at rest and in motion.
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
