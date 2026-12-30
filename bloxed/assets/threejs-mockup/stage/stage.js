// What a scene.js is given: a place to put things, in studs, where every visible thing says how it gets to Roblox.
import * as THREE from 'three'
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js'
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js'
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js'
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js'
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js'
import { convert, own, seen } from './carry.js'
import { bake, plan } from './flipbook.js'
import { made } from './pictures.js'
import { hex, places, properties } from './settings.js'
import { watch } from './watch.js'

export const VIEWS = ['target', 'carries']
// Eight bits draw rings in a dark gradient. Half a step of fixed noise hides them, and the same pixel always gets the same noise.
const DITHER = {
  uniforms: { tDiffuse: { value: null } },
  vertexShader: 'varying vec2 at; void main() { at = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
  fragmentShader: `varying vec2 at; uniform sampler2D tDiffuse;
    void main() { float n = fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715)))); gl_FragColor = vec4(texture2D(tDiffuse, at).rgb + (n - 0.5) / 255.0, 1.0); }`,
}
const VISIBLE = ['isMesh', 'isPoints', 'isLine', 'isSprite', 'isLight']

export function seeded(seed) {
  let state = seed >>> 0
  return () => {
    state = (state + 0x6d2b79f5) >>> 0
    let v = Math.imul(state ^ (state >>> 15), 1 | state)
    v = (v + Math.imul(v ^ (v >>> 7), 61 | v)) ^ v
    return ((v ^ (v >>> 14)) >>> 0) / 4294967296
  }
}

/** A misspelled option would do nothing and say nothing, so it stops here instead. */
function known(name, call, options, takes) {
  for (const key of Object.keys(options)) if (!takes.includes(key)) throw new Error(`${name}: ${call} has no option ${key}. It takes ${takes.join(', ') || 'none'}`)
  return options
}

/** Run something while the camera stays where it is, whatever is done to it. */
function held(camera, run) {
  const names = ['position', 'quaternion', 'rotation'], was = names.map((name) => Object.getOwnPropertyDescriptor(camera, name))
  names.forEach((name, i) => Object.defineProperty(camera, name, { ...was[i], value: new Proxy(camera[name], { set: () => true }) }))
  try {
    run()
  } finally {
    names.forEach((name, i) => Object.defineProperty(camera, name, was[i]))
  }
}

export class Stage {
  constructor(config) {
    this.config = config
    this.pieces = []
    this.missing = new Map() // whatever was ever visible and never declared, and how many there were at once
    this.shaded = new Map() // the shadow settings each mesh had before the piece around it gave it others
    this.chance = seeded(config.seed ?? 1)
    this.random = () => this.chance()
    this.renderer = new THREE.WebGLRenderer({ preserveDrawingBuffer: true, powerPreference: 'high-performance' })
    this.renderer.shadowMap.enabled = true
    this.renderer.debug.onShaderError = (gl, program, vertex, fragment) => {
      const said = [vertex, fragment].map((shader) => gl.getShaderInfoLog(shader)?.trim()).filter(Boolean).join('\n') || gl.getProgramInfoLog(program)
      throw new Error(`a shader does not compile: ${said}`)
    }
    this.scene = new THREE.Scene()
    this.scene.background = new THREE.Color(config.surroundings)
    this.camera = new THREE.PerspectiveCamera(70, config.size[0] / config.size[1], 0.1, 6000)
    this.composer = new EffectComposer(this.renderer, new THREE.WebGLRenderTarget(...config.size, { type: THREE.HalfFloatType, samples: 4 }))
    this.composer.addPass(new RenderPass(this.scene, this.camera))
    this.composer.addPass(new OutputPass())
    this.composer.addPass(new ShaderPass(DITHER))
    this.plain = { color: new THREE.Color(config.surroundings), passes: [...this.composer.passes] }
    // Always this many pixels, whatever the window or the screen: a shader often gives the size of points in pixels, and they would look larger or smaller than in the pictures.
    this.renderer.setSize(...config.size, false)
    this.composer.setSize(...config.size)
  }

  async build(scene) {
    if (typeof scene !== 'function') throw new Error('scene.js has to export default a function: export default function build({ THREE, scene, stage }) { ... }')
    const update = await scene({ THREE, scene: this.scene, stage: this, camera: this.camera })
    this.update = typeof update === 'function' ? update : () => {}
    for (const { object, fate, set } of this.pieces) if (['imports', 'context'].includes(fate)) this.shadows(object, set?.CastShadow !== false, fate === 'context') // for what was added to a group after it was declared
    if (this.pieces.some(p => p.fate === 'rig') && this.pieces.filter(p => ['imports', 'rig'].includes(p.fate)).length !== 1) {
      throw new Error('A rig needs its own model file. Use one rig and no separate mesh imports')
    }
    this.seek(0)
  }

  // Declaring a piece. Each of these also puts it in the scene.

  /** Becomes a file: every mesh in it is exported and imported as a MeshPart. */
  imports(name, object, options = {}) {
    const { set = {}, note, only } = known(name, 'imports', options, ['set', 'note', 'only'])
    this.add(name, object, 'imports', { set, note, only })
    this.shadows(object, set.CastShadow !== false)
    return object
  }

  /** Keep one self contained character intact. Rebuilding it as static parts would discard its skin. */
  async rig(name, file) {
    if (!/^[a-zA-Z0-9_/-]+\.glb$/.test(file)) throw new Error('Choose a GLB in the mockup folder')
    const { GLTFLoader } = await import('three/addons/loaders/GLTFLoader.js')
    const manager = new THREE.LoadingManager()
    manager.setURLModifier(url => {
      if (!url.startsWith('blob:') && !url.startsWith('data:')) throw new Error('Embed all rig textures and buffers in the GLB')
      return url
    })
    const response = await fetch('/mockup/' + file)
    if (!response.ok) throw new Error('Cannot load ' + file)
    const { scene, animations } = await new GLTFLoader(manager).parseAsync(await response.arrayBuffer(), '')
    let skins = 0
    scene.traverse(child => {
      if (child.isSkinnedMesh) {
        skins++
        child.frustumCulled = false // rest bounds cannot cull a bent limb
      }
    })
    if (!skins) throw new Error('The GLB has no skinned mesh')
    if (animations.length > 1) throw new Error('Export one action per rig draft')
    const [clip] = animations
    if (clip && Math.abs(clip.duration - this.config.seconds) > 0.001) throw new Error('Set seconds to the duration of the rig action: ' + clip.duration)
    this.add(name, scene, 'rig', { rig: { file, skins, action: clip?.name ?? null, seconds: clip?.duration ?? 0 }, moves: !!clip })
    if (clip) {
      const mixer = new THREE.AnimationMixer(scene)
      const action = mixer.clipAction(clip).play()
      action.paused = true
      this.poseRig = t => {
        action.time = Math.min(t, clip.duration)
        mixer.update(0)
      }
    }
  }

  /** An animated effect, baked into a sheet of frames for a ParticleEmitter. The target look shows it as it is. */
  flipbook(name, object, options = {}) {
    const { set = {}, note, only, ...frames } = known(name, 'flipbook', options, ['size', 'center', 'seconds', 'blend', 'mode', 'columns', 'rows', 'start', 'sheet', 'gap', 'fade', 'orientation', 'set', 'note', 'only'])
    this.add(name, object, 'flipbook', { set, note, only, book: plan(name, frames) })
    return object
  }

  /** Roblox has its own version. `as` is the class, `set` your first guess at its numbers. Say where particles are born with `center` and `size`, and where a beam runs with `from`, `to` and `across`. */
  rebuilt(name, thing, options = {}) {
    const { as, set = {}, note, only, ...where } = known(name, 'rebuilt', options, ['as', 'set', 'note', 'only', 'center', 'size', 'from', 'to', 'across'])
    if (!as) throw new Error(`${name}: rebuilt needs as: the Roblox class that does this job, such as PointLight or ParticleEmitter`)
    return this.add(name, thing, 'rebuilt', { as, set, note, only, ...places(name, as, where) })
  }

  /** Nothing in Roblox does this. `standIn` says what a player sees instead. */
  targetOnly(name, thing, options = {}) {
    const { standIn, note } = known(name, 'targetOnly', options, ['standIn', 'note'])
    if (!standIn) throw new Error(`${name}: targetOnly needs standIn: what a player sees in its place, or 'nothing'`)
    return this.add(name, thing, 'target_only', { stand_in: standIn, note })
  }

  /** There to judge the piece against, and not handed over. */
  context(name, object, options = {}) {
    known(name, 'context', options, [])
    this.add(name, object, 'context', {})
    this.shadows(object, true, true)
    return object
  }

  /** `solid` leaves out glass and glows. A part in Roblox casts one whatever it is made of. */
  shadows(object, cast, solid = false) {
    for (const each of own(object, this.pieces)) if (each.isMesh && !this.shaded.has(each)) {
      this.shaded.set(each, { castShadow: each.castShadow, receiveShadow: each.receiveShadow })
      Object.assign(each, { castShadow: cast && !(solid && [each.material].flat().every((material) => material.transparent)), receiveShadow: true })
    }
  }

  add(name, thing, fate, more) {
    this.free(name)
    if (more.only && more.only !== 'carries') throw new Error(`${name}: only can be 'carries', for a stand in that the target look does not show`)
    const piece = { name, fate, lost: [], blocked: [], ...more, ...(more.set === undefined ? {} : properties(name, more.set)) }
    if (thing?.isObject3D) {
      const same = this.pieces.find((other) => other.object === thing)
      if (same) throw new Error(`${name} is already declared as ${same.name}`)
      piece.object = thing
      if (!thing.name) thing.name = name
      if (!thing.parent) this.scene.add(thing)
      for (const each of own(thing, this.pieces)) { Object.assign(each, this.shaded.get(each)); this.shaded.delete(each) } // the piece around it no longer speaks for it
    } else if (thing?.isFog || thing?.isFogExp2) {
      piece.fog = thing
      if (!more.only) this.scene.fog = thing
    } else if (thing?.isTexture) {
      piece.light = thing
      if (!more.only) this.scene.environment = thing
    } else if (typeof thing?.render === 'function' && 'needsSwap' in thing) {
      piece.pass = thing
      this.composer.insertPass(thing, this.composer.passes.length - 2) // before the output and its dither
    } else {
      throw new Error(`${name}: this needs an object to show: a mesh, group, light, points, fog, an environment texture or a post processing pass`)
    }
    if (['imports', 'flipbook', 'context'].includes(fate) && !piece.object) throw new Error(`${name}: ${fate} needs a mesh or a group`)
    this.pieces.push(piece)
    return thing
  }

  free(name) {
    if (typeof name !== 'string' || !name.trim()) throw new Error('every piece needs a name')
    if (this.pieces.some((piece) => piece.name === name)) throw new Error(`${name} is already declared: give each piece its own name`)
  }

  // Common pieces.

  /** Glow around bright things. BloomEffect does it in Roblox, with other numbers. */
  bloom(name, look = {}, more = {}) {
    const { strength = 0.5, radius = 0.4, threshold = 0.8 } = known(name, 'bloom', look, ['strength', 'radius', 'threshold'])
    return this.rebuilt(name, new UnrealBloomPass(new THREE.Vector2(...this.config.size), strength, radius, threshold), { as: 'BloomEffect', ...known(name, 'bloom', more, ['set', 'note', 'only']) })
  }

  /** A film look on the whole picture. Roblox has its own, so this one never crosses. */
  tone(name, mapping, options = {}) {
    const { exposure = 1, standIn, note } = known(name, 'tone', options, ['exposure', 'standIn', 'note'])
    this.free(name)
    if (!standIn) throw new Error(`${name}: tone needs standIn, such as 'a ColorCorrectionEffect with Contrast 0.1'`)
    this.film = { mapping, exposure }
    this.pieces.push({ name, fate: 'target_only', stand_in: standIn, note, lost: [], blocked: [], film: true })
  }

  /** Light and reflections from all around, as a color above, one at the horizon and one below. Metal is black without it. A Sky in Roblox is six pictures, so what crosses is the light, as Lighting has it. */
  sky(name, look = {}, more = {}) {
    const { top = '#8fb4e8', horizon = '#dfe6ee', ground = '#4a453e', strength = 1, show = false } = known(name, 'sky', look, ['top', 'horizon', 'ground', 'strength', 'show'])
    const { set = {}, ...others } = known(name, 'sky', more, ['set', 'note', 'only'])
    if (show && others.only) throw new Error(`${name}: show puts the sky behind both pictures, so it cannot go with only`)
    const height = 64, data = new Float32Array(height * 2 * height * 4), colors = [ground, horizon, top].map((color) => new THREE.Color(color)), mix = new THREE.Color()
    for (let y = 0; y < height; y++) {
      const up = Math.sin(((y + 0.5) / height - 0.5) * Math.PI)
      mix.copy(colors[1]).lerp(up > 0 ? colors[2] : colors[0], Math.abs(up) ** 0.5).multiplyScalar(strength)
      for (let x = 0; x < height * 2; x++) data.set([mix.r, mix.g, mix.b, 1], (y * height * 2 + x) * 4)
    }
    const picture = new THREE.DataTexture(data, height * 2, height, THREE.RGBAFormat, THREE.FloatType)
    Object.assign(picture, { mapping: THREE.EquirectangularReflectionMapping, colorSpace: THREE.LinearSRGBColorSpace, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter, needsUpdate: true })
    const pmrem = new THREE.PMREMGenerator(this.renderer), light = pmrem.fromEquirectangular(picture).texture
    pmrem.dispose()
    if (show) this.scene.background = this.plain.sky = picture
    // As the light runs from one color to the next, each of the three is a third of all there is.
    const usual = hex(new THREE.Color(...['r', 'g', 'b'].map((c) => Math.min(1, (strength * colors.reduce((sum, color) => sum + color[c], 0)) / 3))))
    this.rebuilt(name, light, { as: 'Lighting', set: { Ambient: usual, OutdoorAmbient: usual, EnvironmentSpecularScale: 1, ...properties(name, set).set }, ...others })
    this.pieces.at(-1).sky = { top: hex(colors[2]), horizon: hex(colors[1]), ground: hex(colors[0]), strength }
    return light
  }

  /** A player five studs tall, to judge size by. */
  figure(position = [0, 0, 0]) {
    const body = new THREE.Group(), skin = new THREE.MeshStandardMaterial({ color: '#c9ccd1', roughness: 0.8 })
    for (const [size, at] of [[[2, 2, 1], [0, 3, 0]], [[1.2, 1.2, 1.2], [0, 4.6, 0]], [[0.96, 2, 1], [-1.5, 3, 0]], [[0.96, 2, 1], [1.5, 3, 0]], [[0.96, 2, 1], [-0.5, 1, 0]], [[0.96, 2, 1], [0.5, 1, 0]]]) {
      const part = new THREE.Mesh(new THREE.BoxGeometry(...size), skin)
      part.position.set(...at)
      body.add(part)
    }
    body.position.set(...position)
    const others = this.pieces.filter(({ name }) => name.startsWith('player')).length
    return this.context(others ? `player ${others + 1}` : 'player', body)
  }

  // Painting maps. Whatever is painted here is what gets exported.

  /** Smooth noise from 0 to 1 that repeats at the edges. u and v run 0 to 1, cells is how many bumps fit across. */
  noise(u, v, cells) {
    if (!Number.isInteger(cells) || cells < 1) throw new Error(`stage.noise takes cells as a whole number above 0, so that it repeats at the edges, and got ${cells}`)
    this.grid ??= Array.from({ length: 4096 }, seeded((this.config.seed ?? 1) + 77))
    const x = u * cells, y = v * cells, i = Math.floor(x), j = Math.floor(y), a = x - i, b = y - j
    const at = (p, q) => this.grid[((((p % cells) + cells) % cells) * 61 + (((q % cells) + cells) % cells) * 977 + cells * 131) % 4096]
    const s = a * a * (3 - 2 * a), t = b * b * (3 - 2 * b)
    return (at(i, j) * (1 - s) + at(i + 1, j) * s) * (1 - t) + (at(i, j + 1) * (1 - s) + at(i + 1, j + 1) * s) * t
  }

  /** A square map. paint(u, v) returns [r, g, b] or [r, g, b, a], each 0 to 1. Pass data: true for roughness, metalness and other numbers. */
  texture(size, paint, { data = false } = {}) {
    const image = new ImageData(size, size)
    for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) {
      const color = paint((x + 0.5) / size, 1 - (y + 0.5) / size)
      for (let c = 0; c < 4; c++) image.data[(y * size + x) * 4 + c] = Math.round((color[c] ?? 1) * 255)
    }
    return Object.assign(made(image, data ? THREE.NoColorSpace : THREE.SRGBColorSpace), { wrapS: THREE.RepeatWrapping, wrapT: THREE.RepeatWrapping, anisotropy: 8 })
  }

  /** A normal map from a height, height(u, v) from 0 to 1. depth is how deep the bumps are as a share of the map's width: 0.01 is rough stone. */
  normalMap(size, height, depth = 0.01) {
    const step = 1 / size
    return this.texture(size, (u, v) => {
      const x = ((height(u - step, v) - height(u + step, v)) / (2 * step)) * depth, y = ((height(u, v - step) - height(u, v + step)) / (2 * step)) * depth
      const long = Math.hypot(x, y, 1)
      return [x / long / 2 + 0.5, y / long / 2 + 0.5, 1 / long / 2 + 0.5]
    }, { data: true })
  }

  // Looking at it.

  /** Put every piece where it is at `t`, seen from `shot`. `eye(camera)` puts the camera somewhere else, and the scene cannot move it from there. */
  seek(t, shot = 'play', eye) {
    const { fov, position, look_at } = this.config.shots[shot]
    this.poseRig?.(t)
    this.camera.fov = fov
    this.camera.up.set(0, 1, 0)
    this.camera.position.set(...position)
    this.camera.lookAt(...look_at)
    eye?.(this.camera)
    this.camera.updateMatrixWorld()
    // Chance while it plays belongs to the moment, so a flicker is the same every time that moment is drawn.
    const before = [this.chance, Math.random], update = () => this.update?.({ t, camera: this.camera, shot })
    this.chance = Math.random = seeded((this.config.seed ?? 1) + 1 + Math.round(t * 1e4))
    try {
      eye ? held(this.camera, update) : update()
    } finally {
      [this.chance, Math.random] = before
    }
    this.camera.updateProjectionMatrix()
    this.scene.updateMatrixWorld()
    for (let { object } of this.pieces) { while (object?.parent) object = object.parent; if (object && object !== this.scene) object.updateMatrixWorld() } // what the scene took out for now has a place too
    this.camera.updateMatrixWorld()
  }

  /** Draw one moment. `eye` is for the live view, where a person looks round. */
  draw(t, shot = 'play', view = 'target', eye) {
    this.seek(t, shot, eye)
    const undo = this.dress(view, t)
    try {
      this.composer.render(1 / this.config.fps)
    } finally {
      undo()
    }
  }

  /** Change the scene into one of its two views. Returns the way back, so a scene never sees its own things altered. */
  dress(view, t) {
    const before = []
    const set = (target, key, value) => {
      before.push([target, key, target[key]])
      target[key] = value
    }
    for (const piece of this.pieces) {
      const shown = piece.only ? view === piece.only : view === 'target' || piece.fate !== 'target_only'
      // Through its layers, because hiding a group would hide the pieces inside it too.
      if (piece.object && (!shown || (view === 'carries' && piece.player))) for (const each of own(piece.object, this.pieces)) set(each.layers, 'mask', 0)
      for (const [key, thing] of [['fog', piece.fog], ['environment', piece.light]]) {
        if (thing && shown && piece.only) set(this.scene, key, thing)
        else if (thing && !shown && this.scene[key] === thing) set(this.scene, key, null)
      }
      if (piece.pass && !shown) set(piece.pass, 'enabled', false) // and never on: the scene may keep it off
      if (view === 'carries' && piece.carried) for (const [mesh, material] of piece.carried) set(mesh, 'material', material)
      if (view === 'carries' && piece.player && shown) set(piece.player, 'visible', seen(piece.object) && piece.player.play(t, this.camera)) // what the scene hides stays hidden
    }
    const film = view === 'target' && this.film
    set(this.renderer, 'toneMapping', film ? film.mapping : THREE.NoToneMapping)
    set(this.renderer, 'toneMappingExposure', film ? film.exposure : 1)
    return () => { for (const [target, key, value] of before.reverse()) target[key] = value }
  }

  /** Make a note of what is visible now and was never declared. */
  inspect() {
    const declared = new Set(this.pieces.flatMap((piece) => [piece.object, piece.player]).filter(Boolean)), found = new Map()
    this.scene.traverseVisible((object) => {
      if (!VISIBLE.some((kind) => object[kind])) return
      for (let up = object; up; up = up.parent) if (declared.has(up)) return
      const name = `${object.name || 'something with no name'} (${object.type})`
      found.set(name, (found.get(name) ?? 0) + 1)
    })
    const { fog, environment, background } = this.scene, { plain, pieces } = this
    if (fog && !pieces.some((piece) => piece.fog === fog)) found.set('the fog', 1)
    if (environment && !pieces.some((piece) => piece.light === environment)) found.set('the environment light', 1)
    if (background !== plain.sky && !(background?.isColor && background.equals(plain.color))) found.set('the background', 1)
    if (this.renderer.toneMapping !== THREE.NoToneMapping) found.set('the tone mapping', 1)
    for (const pass of this.composer.passes) if (!plain.passes.includes(pass) && !pieces.some((piece) => piece.pass === pass)) found.set(`the ${pass.constructor.name} added to the composer`, 1)
    for (const [name, count] of found) this.missing.set(name, Math.max(count, this.missing.get(name) ?? 0))
  }

  /** The picture just drawn, at any width. */
  pixels(width = this.config.size[0]) {
    const canvas = this.renderer.domElement, height = Math.round((width * canvas.height) / canvas.width)
    this.copy ??= new OffscreenCanvas(1, 1)
    Object.assign(this.copy, { width, height })
    const pen = this.copy.getContext('2d', { willReadFrequently: true })
    pen.imageSmoothingQuality = 'high'
    pen.drawImage(canvas, 0, 0, width, height)
    return pen.getImageData(0, 0, width, height)
  }

  /** Work out what each piece becomes: the materials a file can hold, and the baked flipbooks. */
  async prepare(say = () => {}) {
    await watch(this, say)
    for (const piece of this.pieces) {
      if (piece.fate === 'imports') convert(piece, this.pieces)
      if (piece.fate === 'flipbook') {
        say(`Baking ${piece.name}`)
        await new Promise((resolve) => setTimeout(resolve))
        bake(this, piece)
      }
    }
  }
}
