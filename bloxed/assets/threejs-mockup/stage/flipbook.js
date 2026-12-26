// Turning a live effect into a sheet of frames that a ParticleEmitter can play, and playing it back the way the emitter would.
import * as THREE from 'three'
import { own } from './carry.js'
import { spread, toScreen } from './pictures.js'

const ALONE = 31 // a layer only the piece being baked is on
const isNumber = (value) => typeof value === 'number' && Number.isFinite(value)
const wrap = (value, length) => ((value % length) + length) % length
/** Which frame is up after `n` steps, for each way an emitter can play them. */
const ORDER = {
  Loop: wrap,
  OneShot: (n, frames) => Math.max(0, Math.min(n, frames - 1)),
  PingPong: (n, frames) => { const there = Math.max(1, 2 * (frames - 1)), i = wrap(n, there); return Math.min(i, there - i) },
  Random: (n, frames) => Math.floor((Math.abs(Math.sin(n * 12.9898 + 4.1) * 43758.5453) % 1) * frames), // the same order every time
}

/** Check a flipbook's options and fill in the rest. */
export function plan(name, options) {
  const { size, center, columns = 8, rows = 8, seconds, start = 0, mode = 'Loop', blend = 'add', sheet = 1024, orientation = 'FacingCameraWorldUp' } = options
  const need = (ok, words) => { if (!ok) throw new Error(`${name}: ${words}`) }
  need(Array.isArray(size) && size.length === 2 && size.every((v) => isNumber(v) && v > 0), 'flipbook needs size: [width, height] in studs, large enough to hold the whole effect')
  need(Array.isArray(center) && center.length === 3 && center.every(isNumber), 'flipbook needs center: [x, y, z], the middle of that area')
  need(isNumber(seconds) && seconds > 0, 'flipbook needs seconds: how long one pass through its frames lasts')
  need([columns, rows].every((v) => Number.isInteger(v) && v >= 1 && v <= 16), 'columns and rows are whole numbers up to 16')
  need(mode in ORDER, 'mode is Loop, OneShot, PingPong or Random')
  need(['FacingCamera', 'FacingCameraWorldUp'].includes(orientation), 'orientation is FacingCamera or FacingCameraWorldUp, because the others follow where a particle flies and this one stands still')
  need(['add', 'alpha'].includes(blend), "blend is 'add' for light such as fire, or 'alpha' for something with a body such as smoke")
  need(Number.isInteger(sheet) && sheet >= 64 && sheet <= 4096, 'sheet is the size of the picture in pixels, up to 4096')
  const cell = Math.floor(sheet / Math.max(columns, rows)), gap = options.gap ?? Math.max(2, Math.round(cell / 32))
  need(Number.isInteger(gap) && gap >= 1, 'gap is a whole number of clear pixels round each frame, 1 or more')
  need(cell - gap * 2 >= 8, 'its frames would be smaller than 8 pixels: use fewer frames or a bigger sheet')
  const fade = options.fade ?? (mode === 'Loop' ? seconds / 4 : 0)
  need(isNumber(fade) && fade >= 0 && fade <= seconds, 'fade is how much of a loop is spent blending its end into its start, in seconds')
  return { size, center, columns, rows, seconds, start, mode, blend, sheet, orientation, cell, gap, fade }
}

/** Points are sized in pixels, for the shot. This gives them the size that covers as much of a stud in the sheet. Returns the way back. */
function sized(objects, twins, { unit, pixel, sheet }) {
  const back = [], points = objects.filter((object) => object.isPoints)
  for (const material of new Set(points.map((object) => object.material))) {
    if (material.isPointsMaterial) {
      const { size } = material
      material.size = size * (material.sizeAttenuation ? unit : pixel) * sheet
      back.push(() => { material.size = size })
    } else if (material.isShaderMaterial) {
      if (!twins.has(material)) twins.set(material, Object.assign(material.clone(), {
        vertexShader: `${material.vertexShader.replace(/\bvoid\s+main\s*\(\s*(void)?\s*\)/, 'uniform float pointScale;\nvoid pointMain()')}\nvoid main() { pointMain(); gl_PointSize *= pointScale; }`,
      }))
      const twin = twins.get(material)
      twin.uniforms = { ...material.uniforms, pointScale: { value: pixel * sheet } } // the scene's own uniforms, so it still moves
      for (const object of points) if (object.material === material) { object.material = twin; back.push(() => { object.material = material }) }
    }
  }
  return () => { for (const undo of back) undo() }
}

/** Draw one piece alone, from the front, at each frame's time. Leaves piece.sheet, piece.record and piece.player. */
export function bake(stage, piece) {
  const { renderer, scene } = stage, book = piece.book, { columns, rows, cell, gap, seconds, mode, blend } = book
  const inner = cell - gap * 2, count = columns * rows, side = Math.max(...book.size) // a particle is square
  const fine = Math.max(1, Math.min(4, Math.floor(512 / inner))), wide = inner * fine // drawn larger, then averaged down
  const target = new THREE.WebGLRenderTarget(wide, wide, { type: THREE.HalfFloatType, samples: 4 })
  const center = new THREE.Vector3(...book.center), play = stage.config.shots.play, seat = new THREE.Vector3(...play.position)
  const toward = seat.clone().sub(center).setY(0), away = Math.max(1, seat.distanceTo(center))
  if (toward.length() < 0.01) toward.set(0, 0, 1)
  const place = center.clone().addScaledVector(toward.normalize(), away) // as far off as the shot, for shaders that ask
  const camera = new THREE.OrthographicCamera(-side / 2, side / 2, side / 2, -side / 2, -400, 400)
  camera.position.copy(place)
  camera.lookAt(center)
  camera.layers.set(ALONE)
  camera.updateMatrixWorld()

  // How many studs a point of size 1 covers, and how many studs one pixel of the shot covers at that distance.
  const unit = Math.tan(THREE.MathUtils.degToRad(play.fov / 2)), pixel = (2 * away * unit) / stage.config.size[1]
  // What only one of the two pictures has does not light what is drawn for the other.
  const elsewhere = new Set(stage.pieces.filter(({ object, only, fate }) => object && (piece.only ? fate === 'target_only' : only)).flatMap(({ object }) => own(object, stage.pieces)))
  const raw = new Uint16Array(wide * wide * 4), half = THREE.DataUtils.fromHalfFloat, twins = new Map()
  let broken = false
  const look = (t) => {
    stage.seek(t, 'play', (seen) => { seen.position.copy(place); seen.lookAt(center) }) // what turns to the camera turns to the sheet
    const masks = [], mine = own(piece.object, stage.pieces), resize = sized(mine, twins, { unit, pixel, sheet: wide / side })
    scene.traverse((object) => { if (object.isLight && !elsewhere.has(object)) { masks.push([object, object.layers.mask]); object.layers.enable(ALONE) } })
    for (const object of mine) { masks.push([object, object.layers.mask]); object.layers.enable(ALONE) }
    const { background, fog } = scene, tone = renderer.toneMapping
    Object.assign(scene, { background: null, fog: null })
    renderer.toneMapping = THREE.NoToneMapping
    renderer.setRenderTarget(target)
    renderer.setClearColor(0x000000, 0)
    renderer.clear()
    renderer.render(scene, camera)
    renderer.readRenderTargetPixels(target, 0, 0, wide, wide, raw)
    renderer.setRenderTarget(null)
    renderer.setClearColor(0x000000, 1)
    renderer.toneMapping = tone
    Object.assign(scene, { background, fog })
    for (const [object, mask] of masks.reverse()) object.layers.mask = mask
    resize()
    const small = new Float32Array(inner * inner * 4), share = 1 / (fine * fine)
    for (let y = 0; y < wide; y++) for (let x = 0; x < wide; x++) {
      const to = ((inner - 1 - Math.floor(y / fine)) * inner + Math.floor(x / fine)) * 4, from = (y * wide + x) * 4 // the graphics card counts rows from the bottom
      for (let c = 0; c < 4; c++) {
        const v = half(raw[from + c])
        if (Number.isFinite(v)) small[to + c] += Math.max(0, v) * share
        else broken = true
      }
    }
    return small
  }
  const apart = (a, b) => { let sum = 0; for (let i = 0; i < a.length; i++) sum += Math.abs(a[i] - b[i]); return sum / a.length }

  // Times. A loop that does not already close has its end blended into what came just before its start.
  // There and back again shows both ends once. Every other way shares the time out evenly, and so does Roblox.
  const step = mode === 'PingPong' ? seconds / Math.max(1, count - 1) : seconds / count
  let fade = book.fade
  if (mode === 'Loop' && fade) {
    const first = look(book.start), usual = apart(first, look(book.start + step))
    if (apart(first, look(book.start + seconds)) < usual * 0.5) fade = 0
  }
  const frames = Array.from({ length: count }, (_, i) => {
    const t = i * step, now = look(book.start + fade + t), into = mode === 'Loop' && fade ? (t - (seconds - fade)) / fade : 0
    if (into <= 0) return now
    const before = look(book.start + fade + t - seconds)
    return now.map((v, k) => v * (1 - into) + before[k] * into)
  })
  target.dispose()
  for (const twin of twins.values()) twin.dispose()
  stage.seek(0)

  // Colors brighter than white are scaled down and given back by the emitter's Brightness.
  const tops = frames.flatMap((frame) => { const found = []; for (let i = 0; i < frame.length; i += 4) { const v = Math.max(frame[i], frame[i + 1], frame[i + 2]) / (blend === 'alpha' ? Math.max(frame[i + 3], 1 / 255) : 1); if (v > 1) found.push(v) } return found }).sort((a, b) => a - b)
  const peak = tops.length > inner * inner * count * 0.0005 ? tops[Math.floor(tops.length * 0.98)] : 1
  const width = columns * cell, height = rows * cell, sheet = new Uint8Array(width * height * 4)
  let cropped = 0, filled = 0
  frames.forEach((frame, n) => {
    let seen = 0
    const left = (n % columns) * cell + gap, top = Math.floor(n / columns) * cell + gap
    for (let y = 0; y < inner; y++) for (let x = 0; x < inner; x++) {
      const i = (y * inner + x) * 4, color = [frame[i] / peak, frame[i + 1] / peak, frame[i + 2] / peak]
      // Added light has no opacity of its own. Putting its brightness there keeps the dark parts smooth in eight bits.
      const alpha = Math.round(Math.min(1, blend === 'add' ? toScreen(Math.min(1, Math.max(...color))) : frame[i + 3]) * 255)
      if (!alpha) continue
      if (alpha > 12) seen++
      const to = ((top + y) * width + left + x) * 4
      for (let c = 0; c < 3; c++) sheet[to + c] = Math.round(toScreen(Math.min(1, color[c] / (alpha / 255))) * 255)
      sheet[to + 3] = alpha
      if (!x || !y || x === inner - 1 || y === inner - 1) cropped = Math.max(cropped, alpha / 255)
    }
    filled = Math.max(filled, seen / (inner * inner)) // of the fullest frame
  })
  spread(sheet, width, height, gap)
  // From the last frame to the first, against a usual step and the ones beside it: blending a loop shut takes bigger steps, and none of them is a jump.
  const steps = frames.slice(1).map((frame, i) => apart(frames[i], frame)), beside = [steps[0] ?? 0, steps.at(-1) ?? 0], usual = Math.max(1e-6, ...beside, [...steps].sort((a, b) => a - b)[steps.length >> 1] ?? 0)
  const round = (value) => Number(value.toFixed(3)), { size, orientation } = book
  piece.sheet = { data: sheet, width, height }
  piece.record = {
    name: piece.name, sheet: [width, height], columns, rows, frames: count, fps: round(1 / step), seconds, begins: round(book.start + fade), mode, blend, size, center: book.center, particle: round((side * cell) / inner), orientation,
    gap, cropped: round(cropped), seam: mode === 'Loop' ? round(apart(frames[count - 1], frames[0]) / usual) : 0, peak: round(peak), filled: round(filled), broken, set: piece.set,
  }
  piece.player = new Player(piece.record, sheet)
  scene.add(piece.player)
}

/** One particle playing the sheet: square, facing the camera, frames blended into each other. */
class Player extends THREE.Mesh {
  constructor(record, pixels) {
    const [width, height] = record.sheet, map = new THREE.DataTexture(pixels, width, height)
    Object.assign(map, { colorSpace: THREE.SRGBColorSpace, magFilter: THREE.LinearFilter, minFilter: THREE.LinearMipmapLinearFilter, generateMipmaps: true, needsUpdate: true })
    super(new THREE.PlaneGeometry(record.particle, record.particle), new THREE.ShaderMaterial({
      transparent: true, depthWrite: false, blending: record.blend === 'add' ? THREE.AdditiveBlending : THREE.NormalBlending,
      uniforms: { map: { value: map }, now: { value: 0 }, next: { value: 0 }, into: { value: 0 }, grid: { value: new THREE.Vector2(record.columns, record.rows) }, power: { value: record.peak } },
      vertexShader: 'varying vec2 place; void main() { place = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
      fragmentShader: `varying vec2 place; uniform sampler2D map; uniform float now, next, into, power; uniform vec2 grid;
        vec4 look(float n) { vec2 cell = vec2(mod(n, grid.x), floor(n / grid.x)); return texture2D(map, (cell + vec2(place.x, 1.0 - place.y)) / grid); }
        void main() { vec4 a = look(now), b = look(next); float o = mix(a.a, b.a, into);
          gl_FragColor = vec4(mix(a.rgb * a.a, b.rgb * b.a, into) / max(o, 0.0001) * power, o); }`,
    }))
    this.name = `${record.name} flipbook`
    this.visible = false
    this.record = record
    this.middle = new THREE.Vector3(...record.center)
    this.nearer = Number(record.set?.ZOffset) || 0
  }

  /** Show the frame for time `t`, turned to the camera. Returns whether there is anything to see. */
  play(t, camera) {
    const { fps, frames, mode, orientation, begins } = this.record, at = (t - begins) * fps, n = Math.floor(at), { now, next, into } = this.material.uniforms
    now.value = ORDER[mode](n, frames)
    next.value = ORDER[mode](n + 1, frames)
    into.value = at - n
    // ZOffset changes what it is in front of, and neither its place nor its size in the picture: it comes nearer, and gets smaller by as much.
    const far = camera.position.distanceTo(this.middle) || 1, share = Math.max(Math.min(1, 0.5 / far), 1 - this.nearer / far)
    this.position.copy(this.middle)
    if (this.nearer) this.position.sub(camera.position).multiplyScalar(share).add(camera.position)
    this.scale.setScalar(share)
    if (orientation === 'FacingCamera') this.quaternion.copy(camera.quaternion)
    else this.rotation.set(0, Math.atan2(camera.position.x - this.middle.x, camera.position.z - this.middle.z), 0)
    this.updateMatrixWorld()
    return mode !== 'OneShot' || (at >= 0 && at < frames)
  }
}
