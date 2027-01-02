# Three.js mockups

Settle how a prop, an effect or a scene looks in a browser before building it in Roblox. A change takes seconds to see there, and the same tool measures it against the reference, exports it and checks it against Roblox's limits.

Use a mockup when something has to match a reference, or when nobody has agreed yet how it should look. Skip it for a [greybox](world-building.md), an icon, or a small change to something already approved.

For surface shimmer, [inspect the exported model](gameplay-checks.md#inspect-a-model). For movement and effects, [compare two tunings](gameplay-checks.md) before building the chosen version.

`mockup.py` already has the page, the camera, the clips, the comparison, the exporter and the flipbook baker. Write only the scene.

```sh
python3 <skill-dir>/scripts/mockup.py new shrine --title "Stone shrine" --kind prop   # or effect, or scene
python3 <skill-dir>/scripts/mockup.py render shrine --no-clip   # stills, model, flipbooks and checks, in a few seconds
python3 <skill-dir>/scripts/mockup.py render shrine             # the same with clips
python3 <skill-dir>/scripts/mockup.py compare shrine            # against the reference named in mockup.json
python3 <skill-dir>/scripts/mockup.py serve shrine              # live, for a person to look around in
python3 <skill-dir>/scripts/mockup.py pack shrine --approved "THEIR WORDS"
```

It needs Python 3.9, any Chromium browser, which stays hidden, and ffmpeg for clips. Three.js comes from the project when it has it. Otherwise it is downloaded once and checked against a pinned hash. `render` and `compare` take `--three FOLDER` and `--browser PATH` to use the ones you name.

For [Painterly 3D Pixel Art](painterly.md), use `new clearing --style painterly` instead of the ordinary starter. The same render and approval steps apply.

## Order of work

1. **Open the reference.** Put it in `shrine/reference/`, which git leaves out, and name it under `reference` in `mockup.json`. Look at every frame of a clip, not one still. Write down what moves and how fast. Set `seconds` to the length of the clip, because only the time both have is compared.
2. **Line up the camera with plain boxes.** Use sizes you know: a player is 5 studs tall, a door about 7. Run `compare` and open `out/compare/sheet.png`. In its last column red is where the reference is brighter and cyan where the mockup is, so a dark thing on a light ground shows in the other color. Change one number at a time until the big edges turn gray. If the reference's camera moves, move `camera` in the function `scene.js` returns.
3. **Shapes, then light, then surfaces, then effects.** Render and compare after each. A wrong light makes a right surface look wrong.
4. **Movement.** Give each thing that moves its own region in `mockup.json`, so a flame and its sparks are measured apart. [What its lines mean](#movement) is below.
5. **Look at what the reference never shows.** Players walk around it. Add shots from behind, from above and close up, and one in plain light: a dark scene hides the asset. The function `scene.js` returns is told which `shot` it is drawing. Lamps that are only there to see by go to `stage.context`. Every shot is drawn at every time in `stills`, so keep that list short.
6. **Show a person, and stop.** See below.
7. **Hand over.** `pack` writes `handoff/`: the model, the pictures, every number and two scripts. `build.luau` makes the lights, emitters, beams and decals in Studio, and `motion.luau` has them move and change in the game as they did in the mockup. `HANDOFF.md` has the steps in order.
8. **Compare the build.** For each shot `HANDOFF.md` has a line that stands Studio's camera where the mockup's was, a name to save the capture under, and the command that measures it against what carries over. The lamps of a shot in plain light stay behind, so compare its shapes and colors there, and not how bright it is.

Go round steps 2 to 5 until no line of `compare` is marked `look` and nobody would spot a difference without being told where to look. Two rounds in a row that clear nothing end it too. Then go to step 6 with everything you can still find on the list for the person, even what you know how to fix. The numbers say where to look. They cannot say it looks right.

### Without a reference

Write down first what the request asks for: what it is, where a player meets it, and what they have to see first. Skip step 2 and `compare`. Go round steps 3 to 5 until the `play` shot shows each of those to somebody who was not told. Two rounds in a row that make none of them clearer end it too. Then go to step 6, with everything you made up yourself on the list for the person.

### Movement

`compare` measures the first 6 seconds both clips have, in the whole picture and in each region.

| Line | What it says |
|---|---|
| `speed` | How far things travel in a second, as a share of the picture's height, and which way. Sparks, water, rising flames. Slow smoke changes shape before it gets far and reads too fast in both clips, so follow one wisp yourself |
| `shapes last` | How long a shape stays the same where nothing goes one way. A boiling flame, a wheel, a swinging lantern. It never says which way, so follow one mark on a wheel yourself: one that turns backwards reads the same |
| `flicker` | How often the light comes and goes, and by how much. Only where light makes most of the change, so give a wall that is lit a region without the flame in it |
| `movement` | How much changes from moment to moment, everything together |

A missing line means that `compare` could not tell. That is so for what happens once, such as a door or a flash, and for much of what moves in a clip under 2 seconds. Judge those in `side-by-side.mp4` and in `strip.png`, where each picture is a twelfth of a second after the last.

## A person approves the look

`pack` takes what a person said about these pictures, and nothing for Studio is made before that: no setup script, no upload. A message from before the pictures existed, such as "take it as far as you can", covers steps 1 to 5. Every render already makes the model and the flipbooks, so nothing is lost by waiting.

Send these, then stop:

- `out/compare/side-by-side.mp4`, which plays the reference on the left and the mockup on the right, with every line still marked `look` and every difference you can still find. When the reference is one picture, send `out/compare/sheet.png` instead. Then the movement is yours, and so it is without a reference: send `out/clips/play-target.mp4` and `play-carries.mp4` as well.
- `out/sheet.png`, which has the target look beside what carries over. Say plainly that Roblox will look like the second one, and that its light, glow and particles are a forecast, because Three.js drew them there too.
- What does not cross and what a player sees in its place.
- What you had to guess: its size, the sides the reference never shows, and whether the design is yours to use.
- One question: is this the look?

A yes is for the pictures they saw. After a change that shows, send new ones. When only a `note` or a number for Studio changed, render and `pack` again with the same words. It says so when the pictures are not the ones those words were about. What people added to `handoff/` stays there, and so do their asset IDs.

Somebody who has the pictures and still asks for the files has decided. Run `pack` with those words, and say in your answer that the look is still open.

## Writing the scene

`new` starts from a small scene that uses almost every call. Read it before replacing it. One unit is one stud and y is up. The function `scene.js` returns places everything for a time `t`: work only from `t`, so the same moment always draws the same picture. Chance comes from `stage.random()`, and whatever stays the same from moment to moment, such as where a spark starts, is picked in `build`. `build` may be async. `await` your own pictures and models, loaded from `new URL('./rock.png', import.meta.url).href`, and take anything from Three.js with `import ... from 'three/addons/...'`. A scene can load every file in its folder except those in `reference/`, `out/`, `handoff/`, `node_modules/` and folders that start with a dot. The background is `surroundings` in `mockup.json`, or the sky with `show: true`. For one shot, stand a backdrop behind it with `stage.context`.

Every visible thing is declared once, by how it reaches Roblox. Each call also adds it to the scene, and a `note` on it reaches whoever builds it in Studio. A piece can sit inside another, such as a light in a lantern: declare both.

| Call | Use it for |
|---|---|
| `await stage.rig(name, 'character.glb')` | One self contained skinned GLB with zero or one action. Set `seconds` to its duration. Use this as the only model. Both views show the original file and handoff keeps its exact bytes. Verify the skeleton, materials and animation in Studio after approval. |
| `stage.imports(name, mesh, { set })` | Meshes. `set: { Material: 'Metal' }` names the Roblox material when there are no roughness and metalness maps |
| `stage.flipbook(name, object, { size: [w, h], center, seconds, blend })` | Fire, smoke, magic: anything a shader animates. `size` is the area it needs with clear space around it. `blend` is `'add'` for light and `'alpha'` for something with a body. `mode` is `'Loop'` unless you say `'OneShot'`. The end of a loop is blended into its start over a quarter of its time, unless the drawing itself repeats after `seconds`. A glow that never moves takes `columns: 1, rows: 1`. `set` adds emitter properties such as `ZOffset` |
| `stage.rebuilt(name, thing, { as, set })` | What Roblox has its own class for: a PointLight, a ParticleEmitter, a Beam, a Decal. `set` is your first guess at its properties, at its strongest moment. A picture it names, such as `Texture: 'spark.png'` beside `scene.js`, is handed over with it. For an emitter say where particles are born, with `center` and `size`. For a Beam say where it runs, with `from` and `to`, and with `across` when it does not face the camera. One strip is one Beam. A Decal is a mesh with a `PlaneGeometry`: turn the mesh, not its geometry. For one that glows add `EmissiveMaskContent`, white where it glows, with `EmissiveStrength` and `EmissiveTint` |
| `stage.sky`, `stage.bloom` | Light from all around, and glow. Rebuilt as Lighting and BloomEffect |
| `stage.targetOnly(name, thing, { standIn })` | What nothing in Roblox does. `standIn` says what a player sees instead |
| `stage.tone(name, THREE.ACESFilmicToneMapping, { exposure, standIn })` | A film look on the whole picture. It never crosses |
| `stage.context(name, object)`, `stage.figure([x, y, z])` | The room around it, and a player to judge size by. Neither is handed over |

In `set`, write a color as `'#ffaa33'`, a range as `[1, 2]`, and what changes over a particle's life or along a Beam as `[[0, 1], [1, 0]]`.

What moves, turns, comes and goes, or gets stronger and weaker is read from the scene while it plays, and handed over:

- An effect is as strong as its material's `opacity`, or as its `color` with additive blending. A strength that only a shader knows is not read.
- `center`, `from` and `to` say where an effect is when it first shows.
- The object of an emitter moves only when the emitter itself does. Make its particles fly by moving the points in it.

`stage.texture(size, paint)`, `stage.normalMap(size, height)` and `stage.noise(u, v, cells)` paint maps that export. When the target uses something that cannot cross, declare that with `stage.targetOnly` and add its replacement with `only: 'carries'`, as an import, a flipbook or something rebuilt. The second picture then shows the replacement.

In `mockup.json`, `play` is the distance a player really sees it from. A `reference` looks like this. Its regions are `[left, top, width, height]` as shares of that file, from 0 to 1:

```json
"reference": { "about": "Shrine from the art lead", "file": "reference/shrine.mp4", "shot": "play", "start": 0,
  "regions": { "flame": [0.42, 0.1, 0.16, 0.4], "wall": [0, 0, 0.3, 0.5] } }
```

## Reading the checks

A line marked `FAIL` would break in Roblox. Fix it. A line marked `look` is a difference to weigh. The ones that need a decision:

| Check | What to do |
|---|---|
| `look.gap` | What carries over looks different from the target. Move that light or color into the maps, the meshes or a flipbook, or ask the person to judge the second picture |
| `roblox.lost` | Something has no way across, or a place or a number is missing: a material setting, a Beam with no ends, a light with no `Brightness`. Do what the line says before `pack`, because the builder gets whatever is left as a known difference |
| `mockup.repeatable` | Something runs on a clock, an unseeded random number or what the last frame left behind |
| `roblox.volume` | A flat sheet. Give it depth, or make it a Beam, a Decal or a flipbook |
| `look.flipbook` | The effect touches the edge of its frame, or the loop jumps. Give it more room, or a longer `fade` |

## Traps

- Additive blending multiplies color by opacity. A sprite that fades in both falls off twice.
- Tone mapping turns strong orange to tan, and Roblox has its own. Leave it off, or declare it with `stage.tone`.
- What turns to face the camera has to turn after the camera moves: move `camera`, call `camera.updateMatrixWorld()`, then turn it.
- A Beam ripples where it gets wider. Give it more `Segments`.
- Roblox does not say which end of a Beam's picture sits at `from`. Look in Studio, and turn the picture when it is the wrong way round.
- With `Orientation: 'VelocityParallel'` a particle's width lies along its flight, so draw a streak lying down.
- Light falls off with distance in Three.js, and `Range` cuts it off in Roblox. The numbers never match one to one, so tune them in Studio against the pictures.
- Glass lit from the inside goes hazy unless its opacity is low.
- Roblox multiplies a glow by the color map under it. Paint that map light where something glows.
- A map painted pixel by pixel is what makes a scene slow to build. Paint it at 256 while you work.
- Video washes out small bright dots such as sparks. Compare a clip with a clip, not with a still.

## In Studio

`HANDOFF.md` has the steps in order. `build.luau` finds the imported model and makes everything around it, and says in the Output what it could not do. Run it again after every change. Two answers at its top are yours: `TURN`, when the effects are on the wrong side of the model, and `WHOLE_PLACE`, when the mockup may change the light of the whole place. What neither can settle:

- **A steady flame.** Its emitter keeps two particles on the same frame, one fading in while the other fades out. If they drift apart in Studio, step the sheet on a BillboardGui from a client script.
- **Movement.** Nothing moves until the game runs `motion.luau`, so judge it in a playtest. `HANDOFF.md` names what is left for a script of yours, such as a burst that has to be told when.
- **Shadows.** Judge a light's shadows with `Lighting.LightingStyle` on Realistic, which only the Properties window can change, and again at a low graphics level.
- **Phones.** They drop flipbooks when memory runs low. Check that the effect still reads as itself with the flipbook off.

Upload with the [asset steps](asset-pipeline.md#upload-and-load-checks), and judge the build from the [five views](visual-diagnostics.md#five-views).

## Current sources

- Meshes: [specifications](https://create.roblox.com/docs/art/modeling/specifications) and the [importer](https://create.roblox.com/docs/studio/importer)
- Maps: [texture specifications](https://create.roblox.com/docs/art/modeling/texture-specifications) and [SurfaceAppearance](https://create.roblox.com/docs/art/modeling/surface-appearance)
- Effects: [particle emitters](https://create.roblox.com/docs/effects/particle-emitters) and [post processing](https://create.roblox.com/docs/environment/post-processing-effects)
- Uploads: [Open Cloud assets](https://create.roblox.com/docs/cloud/guides/usage-assets)

The limits in `mockup.py` were read on 2026-12-25. Check the page before relying on one.
