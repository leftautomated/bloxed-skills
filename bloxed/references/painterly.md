# Painterly 3D Pixel Art

Use this when the brief asks for painterly pixel art in a 3D world. Keep the project's existing style otherwise. Start from the subject, play distance and action in the brief. The palette and timings here are editable examples.

## Try the clearing

The standalone [mockup tool](threejs-mockups.md) needs Python, Chromium and ffmpeg for clips. Use a fresh local directory.

```sh
python3 <skill-dir>/scripts/mockup.py new clearing --style painterly
python3 <skill-dir>/scripts/mockup.py render clearing
python3 <skill-dir>/scripts/mockup.py serve clearing
```

In Bloxed use `python3 packages/mockup/mockup_cli.py` with those same arguments. Edit the draft under `.local/mockups/clearing/`. Save through that CLI for a person to judge in Mockup Lab. Only a person can approve there. Keep references local. Do not use standalone pack to bypass the lab, build in Studio before approval or treat a look approval as upload permission.

This is a three second look study. The ochre trail should lead past a small traveler to the mossy sun marker. In `out/sheet.png`, read the persimmon scarf first, then the raised blade, then a single sweep and sparks, then open space again. Watch both play clips at normal speed. Both views come from Three.js. The right side forecasts what carries over. Verify it in the destination game after approval.

## Build from play distance

1. **Block the route.** For a playable scene follow [world building](world-building.md) first. In Bloxed export and playtest the Environment Lab greybox before dressing. Reuse its floor, blockers, clearances and sightlines. Translate the checked marks into the same stud coordinates in the draft. Replace `pathX` and `halfWidth` with the route and verge widths. For a path that doubles back, sample distance to the nearest segment. Keep the ground paint, scatter exclusion and wind patches on that same curve. The preview floor supplies no navigation or hit detection.
2. **Set the scale.** In `mockup.json`, the play camera looks down about 39° at 12° vertical FOV. At distance d, view height is 2d tan(FOV/2), about 28.4 studs here. At 216 logical rows that is about 7.6 pixels per stud in the focus plane. A vertical five stud figure projects to about 30 pixels after tilt. Keep the scarf, eyes and weapon separated at that size. Set `pixelStep` in `scene.js` to a common divisor of the output dimensions. Here each logical cell spans 3 × 3 output pixels. Double output dimensions and step together to retain the look. Check the turn shot for hidden intersections.
3. **Cut the silhouettes.** Group the figure into boots, coat, hood, trailing scarf and sword with distinct pivots. Use a few large planar faces, bevel only light catching rims and break symmetry with a chip, tuft or overhang. Give thin shapes depth. Keep hard normals and sample inside padded palette swatches. The example's `batch` combines closed shapes by pivot with a shared atlas. Split large batches by spatial cell for culling. Keep a simple collision hull independent of decorative facets.
4. **Paint masses before flecks.** Squint at three values first. Reserve the warmest accent for the subject. Paint the trail and grass with short ramps from cool petrol shade to honey or leaf yellow. Break the verge with irregular islands. Reuse the broad `light(x, z)` pattern on soil and plants, then layer smaller strokes near edges. Keep a quiet patch behind the swing. Use matte, nonmetal surfaces and let the facet planes carry detail. Leave moving shadows to the sun.
5. **Scatter in families.** Set `seed` once per variation. Group leaning blades into uneven clumps, leave gaps, and cluster blossoms of one hue. Reserve large, dark crowns for framing. Remove any tangent between the foreground and the traveler or marker. Animate a handful of rooted groups with a shared wave and position dependent phase. Sample absolute time so scrubbing back to the same pose reproduces it. Stop wind while judging edge crawl.
6. **Stage one action.** In the example the shoulders load from 0.92 to 1.25 s, the sword cuts through 1.54 s, and the crescent is visible for about 0.21 s. Sparks leave the tip and clear before recovery ends at 2.12 s. Keep arcs on the weapon side. Move the arm or camera when the blade crosses the face. First test the poses with sparks off. Use a few square flecks in contrasting colors and avoid a full frame flash. Keep the tell readable if particles drop. These rigid transforms preview timing, not a rig or damage window.

## Translate to Roblox

Checked against Creator Hub on 2026-12-28. Recheck [current feature status](https://create.roblox.com/docs/best-practices.json) before building.

| Intent | What to use and what to verify |
|---|---|
| Stepped edges | The target's full frame ShaderPass is browser only. In Roblox shape the contour in the mesh. For [sharp textures](https://create.roblox.com/docs/parts/textures-decals), set `ResampleMode` to `Enum.ResamplerMode.Pixelated` on SurfaceAppearance, Texture or Decal in Studio. This affects sampling, not silhouettes, terrain, MaterialVariant or MeshPart.TextureID. Check the imported map binding. Use [same size maps](https://create.roblox.com/docs/art/modeling/surface-appearance) at original resolution. Distant mipmaps still blend. Pixelated textures remain resident and uncompressed, so avoid oversized copies. |
| Elevated framing | Match the play pose and vertical FOV with the local [Camera](https://create.roblox.com/docs/reference/engine/classes/Camera). Keep aim and Focus on the player region while following. Check roofs, tree cover, streaming and the narrowest screen. For a published game keep perspective while orthographic projection is Studio beta. Optional Studio study with the beta enabled by a person can use ProjectionType Orthographic and OrthographicSize near 28.4 for vertical framing. |
| Dappled light | Keep broad color variation in the ground map. Compare warm directional shadows with cool OutdoorAmbient using [Lighting](https://create.roblox.com/docs/environment/lighting) in an approved test scene. Compare Soft and Realistic at low graphics. ShadowSoftness requires Realistic. Keep global changes scoped to an authorized place. Recheck contact at the boots and marker with shadows disabled. |
| Weapon and motion | The example exports a solid crescent and rigid sparks. In gameplay drive a brief mesh sweep or a [Trail](https://create.roblox.com/docs/effects/trails) between two blade attachments with short Lifetime, then a bounded [ParticleEmitter burst](https://create.roblox.com/docs/reference/engine/classes/ParticleEmitter#Emit) with Rate zero. Stop and clear on interruption. Keep particles and wind cosmetic on the client. The server validates hits, range and cooldown independently. |

## Decide what to keep

Compare the still, slow pan, turn and attack at phone size. If the path disappears in grayscale, adjust the value groups. If grass sparkles while the camera moves, widen the strokes or reduce distant detail before increasing resolution. If the arc merges into the trail, darken the patch behind it. If the second view loses the subject, put more of the separation in geometry and color.

After approval compare the same route on a real baseline phone at low and typical graphics. Record device, quality, frame time spikes and memory at rest, moving through foliage and during repeated attacks. Compare against the project's budget. Use the [performance guide](performance-patterns.md) and [rendering diagnostics](https://create.roblox.com/docs/performance-optimization/improve). Prefer shared opaque meshes and maps, cull distant grass, freeze far wind and remove small shadow casters and overlapping transparent layers first. Retest the action without extra sparks and at reduced frame rate. Report untested devices, camera compromises and any Studio differences separately from browser results.
