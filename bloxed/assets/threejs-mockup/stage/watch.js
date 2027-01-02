// Playing it through once, a moment at a time, to see what each piece does: where it goes, when it is there and how strong it is.
// No file and no class in Roblox has any of that, so whoever writes the script needs it.
import * as THREE from 'three'
import { bytes, CROSSES, own, placed, say, seen } from './carry.js'

const MOST = 900 // moments to look at, however long it lasts
const LIT = 0.02 // the share of its strongest moment under which a light may as well be off
const SWARM = ['ParticleEmitter', 'Trail', 'Fire', 'Smoke', 'Sparkles', 'Explosion'] // many small things that each move, grow and fade on their own
const SIDES = { Top: [0, 1, 0], Bottom: [0, -1, 0], Right: [1, 0, 0], Left: [-1, 0, 0], Back: [0, 0, 1], Front: [0, 0, -1] } // as Roblox calls them
const fixed = (values, digits) => values.map((v) => Number(v.toFixed(digits)))
const place = (object) => new THREE.Vector3().setFromMatrixPosition(object.matrixWorld).toArray()
const differ = (rows, slack) => rows.some((row) => row.some((v, k) => Math.abs(v - rows[0][k]) > slack))
const beside = (point, way) => point.map((v, i) => v + way[i])
/** Which way a light shines: at its target, or for one with a shape, which has none, the way it is turned. */
const aim = (light) => (light.target ? place(light.target) : light.isRectAreaLight ? light.getWorldQuaternion(new THREE.Quaternion()).toArray() : [])

/** The lights a piece is made of, when it is declared as one: itself, or those in its group. */
function lightsOf({ object, as }, pieces) {
  if (object?.isLight) return [object]
  return object && /Light(ing)?$/.test(as) ? own(object, pieces).filter((each) => each.isLight) : []
}

/** When it was there, as [[from, to], ...] in seconds. Undefined when it always was. */
function spans(there, every, seconds) {
  if (there.every(Boolean)) return undefined
  const found = []
  there.forEach((on, i) => {
    if (on && !there[i - 1]) found.push([i * every, seconds])
    else if (!on && there[i - 1]) found.at(-1)[1] = i * every
  })
  return found.map((span) => fixed(span, 3))
}

/** Everything about how a mesh looks, and everything about its shape, that a file has only once. */
const looks = (material) => [material.uuid, material.visible, ...['color', 'emissive'].map((key) => material[key]?.getHex()), ...['emissiveIntensity', 'opacity', 'roughness', 'metalness'].map((key) => material[key]),
  ...CROSSES.map((key) => material[key]).filter(Boolean).flatMap((map) => [map.uuid, map.version, placed(map)])].join()
const shapes = ({ geometry: { index, drawRange, attributes: { position } }, morphTargetInfluences = [] }) => [position?.id, (position?.data ?? position)?.version, index?.id, index?.version, drawRange.start, drawRange.count,
  ...morphTargetInfluences.map((v) => v.toFixed(3))].join()

const now = new THREE.Matrix4(), axes = [0, 1, 2].map(() => new THREE.Vector3())
/** Whether anything is left of what this turns and sizes, or it is flat. Leaves its three sides in `axes`: extractBasis makes up its own when there is nothing left. */
function sizeless(matrix) {
  const long = axes.map((axis, k) => axis.setFromMatrixColumn(matrix, k).length())
  return Math.min(...long) < 1e-6 || Math.abs(matrix.determinant()) < 1e-6 * long[0] * long[1] * long[2]
}
/** How something got here from where it was: how far it has turned, and whether anything stretched it on the way. What has shrunk to nothing keeps the turn it had. */
function went(back, here, last = [0, 0, 0, 1]) {
  const gone = sizeless(now.multiplyMatrices(here, back)), stretched = axes.some((axis, k) => Math.abs(axis.length() - 1) > 0.005 || Math.abs(axis.dot(axes[(k + 1) % 3])) > 0.005)
  return { stretched, turn: gone ? last : new THREE.Quaternion().setFromRotationMatrix(now.makeBasis(...axes.map((axis) => axis.normalize()))).toArray() }
}

/** A rebuilt thing at this moment. How strong it is is how opaque, and where it adds its light, how bright. With several materials each has its own, so nobody can say. */
function glance({ as, object }, pieces) {
  const mine = own(object, pieces), drawn = mine.filter((each) => each.material), all = drawn.flatMap((each) => each.material), one = new Set(all).size === 1 ? all[0] : undefined
  const adds = one?.blending === THREE.AdditiveBlending, tinted = all.find((material) => material.color && !material.vertexColors), bright = adds && one.color ? Math.max(...one.color) : 1
  return {
    there: seen(object), at: (drawn.length === 1 ? drawn[0] : object).matrixWorld.clone(), power: bright * (one?.transparent || adds ? one.opacity : 1), color: tinted && bytes(tinted.color),
    tint: one && one === tinted && bright > 0 ? bytes(one.color.clone().multiplyScalar(1 / bright)) : [0, 0, 0], shape: SWARM.includes(as) ? '' : drawn.filter((each) => each.isMesh).map(shapes).join(), slid: one?.map ? placed(one.map) : '',
  }
}

/** The points that tell where a rebuilt thing is and how it is turned. Dust that turns about the way it flies has not moved, and neither has a beam that turns about its own length to face the camera. */
function marks({ as, set, place: { position, from, to, across } }, at) {
  if (from) return [from, to, ...(across ? [beside(from, across)] : [])]
  const here = position ?? new THREE.Vector3().setFromMatrixPosition(at).toArray()
  return [here, ...(SWARM.includes(as) ? [SIDES[set.EmissionDirection] ?? SIDES.Top] : [SIDES.Top, SIDES.Right, SIDES.Back]).map((side) => beside(here, side))]
}

/** Where a rebuilt thing is and how large. A block or a decal has a size of its own and then a turn, in degrees, as its Orientation has it. Anything else fills an upright box. */
function measured({ as, object }, pieces) {
  const mine = own(object, pieces).filter((each) => each.geometry), box = new THREE.Box3(), size = new THREE.Vector3(), at = new THREE.Vector3()
  if (/Part$|^Decal$/.test(as) && mine.length === 1) {
    const [{ geometry, matrixWorld }] = mine, turn = new THREE.Quaternion(), scale = new THREE.Vector3()
    geometry.computeBoundingBox()
    matrixWorld.decompose(at, turn, scale)
    const { x, y, z } = new THREE.Euler().setFromQuaternion(turn, 'YXZ'), degrees = [x, y, z].map(THREE.MathUtils.radToDeg)
    geometry.boundingBox.getSize(size).multiply(scale)
    return { position: fixed(geometry.boundingBox.getCenter(at).applyMatrix4(matrixWorld).toArray(), 2), size: fixed(size.toArray().map(Math.abs), 2), ...(degrees.some((v) => Math.abs(v) > 0.05) ? { orientation: fixed(degrees, 2) } : {}) }
  }
  for (const each of mine) box.expandByObject(Object.assign(Object.create(each), { children: [] }), true) // without the pieces inside it, which are their own
  return box.isEmpty() ? {} : { position: fixed(box.getCenter(at).toArray(), 2), size: fixed(box.getSize(size).toArray(), 2) }
}

/** Leaves what it saw on each piece, and everything where it is at 0 s, which is what the file gets. */
export async function watch(stage, beat = () => {}) {
  const { seconds, fps } = stage.config, { pieces } = stage, every = Math.max(1 / fps, seconds / MOST), count = Math.max(1, Math.round(seconds / every)), step = Number(every.toFixed(4))
  const meshes = pieces.filter(({ fate }) => fate === 'imports').flatMap((piece) => own(piece.object, pieces).filter((each) => each.isMesh).map((mesh) => ({ piece, mesh, frames: [], there: [] })))
  const known = new Set(meshes.map(({ mesh }) => mesh)), lamps = [], effects = [], inside = []
  for (const piece of pieces.filter(({ object, fate }) => object && fate !== 'imports')) {
    const lights = piece.fate === 'rebuilt' ? lightsOf(piece, pieces) : [], light = lights.length === 1 || piece.as === 'Lighting' ? (lights.find((each) => each.isDirectionalLight) ?? lights[0]) : undefined
    if (light) {
      lamps.push({ piece, light, moments: [] })
      const drawn = piece.as === 'Lighting' ? [] : own(piece.object, pieces).filter((each) => each.isMesh || each.isPoints || each.isSprite || each.isLine)
      if (drawn.length) piece.lost.push(`has more in its group than a light, and only its light is handed over: declare ${drawn.slice(0, 3).map((each) => each.name || each.type).join(' and ')} on its own`)
    } else if (lights.length) piece.lost.push(`holds ${lights.length} lights, and a ${piece.as} is one: declare each on its own`)
    else {
      if (['rebuilt', 'flipbook'].includes(piece.fate)) effects.push({ piece, moments: [] })
      const mine = own(piece.object, pieces), lit = mine.filter((each) => each.isLight)
      if (lit.length && !piece.object.isLight && !(piece.fate === 'context' && !mine.some((each) => each.isMesh || each.isPoints || each.isSprite || each.isLine))) inside.push({ piece, lit, on: new Set() })
    }
  }
  let last = performance.now()
  for (let i = 0; i < count; i++) {
    if (performance.now() - last > 2000) { await beat(''); last = performance.now() } // still at work
    stage.seek(i * every)
    stage.inspect()
    for (const { light, moments } of lamps) moments.push({ power: seen(light) ? Math.max(0, light.intensity) : 0, color: bytes(light.color), at: [...place(light), ...aim(light)] })
    for (const { piece, moments } of effects) moments.push(glance(piece, pieces))
    for (const { lit, on } of inside) for (const light of lit) if (seen(light) && light.intensity > 0) on.add(light)
    for (const piece of pieces) if (piece.fate === 'imports') for (const each of own(piece.object, pieces)) if (each.isMesh && !known.has(each)) say(piece.lost, piece, each, 'is added while it plays, and the file has what is there at 0 s: have it there from the start, and show it with visible')
    for (const each of meshes) {
      const { mesh, piece } = each, form = shapes(mesh), look = [mesh.material].flat().map(looks).join() + ([mesh.material].flat().some((material) => material.vertexColors) ? mesh.geometry.attributes.color?.version : '')
      each.there.push(seen(mesh))
      if (!i) Object.assign(each, { world: mesh.matrixWorld.clone(), back: mesh.matrixWorld.clone().invert(), look, form, none: sizeless(mesh.matrixWorld) })
      if (!i && each.none) say(piece.blocked, piece, mesh, 'has no size at 0 s, which is what the file gets: have it at its full size there, and grow it from a script')
      if (look !== each.look) say(piece.lost, piece, mesh, 'changes its color, glow or maps as it plays, and the file has them as they are at 0 s: change them from a script')
      if (form !== each.form) say(piece.lost, piece, mesh, 'changes its shape as it plays, and the file has the one it has at 0 s')
      // How it got here from where the file has it.
      const { turn, stretched } = went(each.back, mesh.matrixWorld, each.frames.at(-1)?.slice(3))
      if (stretched && !each.none) say(piece.lost, piece, mesh, 'changes size or shape as it plays, and the file has it as it is at 0 s')
      each.frames.push(fixed([...place(mesh), ...turn], 4))
    }
  }
  // The gameplay camera may look into a hut whose front the scene leaves out. What only another shot shows is a part of the asset too.
  const elsewhere = new Set()
  for (const shot of Object.keys(stage.config.shots)) if (shot !== 'play') for (const t of stage.config.stills) {
    stage.seek(t, shot)
    for (const { mesh } of meshes) if (seen(mesh)) elsewhere.add(mesh)
  }
  stage.seek(0)

  stage.watched = new Map(meshes.map(({ piece, mesh, frames, there, world, none }) => {
    const shown = spans(there, every, seconds), other = shown?.length === 0 && elsewhere.has(mesh)
    if (other) say(piece.lost, piece, mesh, 'is hidden in play and seen in another shot, and the file always has it: hide it from a script where a player should not see it')
    return [mesh, { world, seen: !none && (!shown || shown.length > 0 || other), shown: other ? undefined : shown, motion: differ(frames, 0.002) ? { every: step, frames } : undefined }]
  }))
  for (const { piece, light, moments } of lamps) {
    const top = moments.reduce((most, each) => (each.power > most.power ? each : most)), on = moments.filter(({ power }) => power > LIT * top.power), first = moments[0].power > LIT * top.power ? moments[0] : top
    const { type, distance, angle, width, height } = light, way = first.at.slice(3)
    piece.lamp = { position: fixed(first.at.slice(0, 3), 2), color: top.color, three: { type, intensity: Number(top.power.toFixed(3)), distance, angle, width, height }, ...(way.length === 3 ? { look_at: fixed(way, 2) } : way.length ? { turn: fixed(way, 4) } : {}) }
    if (!top.power) { piece.lost.push('is never on in play: declare it with stage.context when it is only there to see by'); continue }
    const unsaid = ['PointLight', 'SpotLight', 'SurfaceLight'].includes(piece.as) ? ['Brightness', ...(distance ? [] : ['Range'])].filter((key) => !(key in piece.set)) : []
    if (unsaid.length) piece.lost.push(`has no ${unsaid.join(' and no ')} in set, and Studio then uses what every new light has, however it looks here: give your first guess`)
    // No light in Roblox flickers, moves or fades by itself. The strength is a share of the strongest moment, which is what set speaks of.
    if (differ(moments.map(({ power }) => [power]), LIT * top.power)) piece.strength = { every: step, values: fixed(moments.map(({ power }) => power / top.power), 3) }
    if (differ(on.map(({ at }) => at), 0.002)) Object.assign(piece, { moves: true, motion: { every: step, frames: moments.map(({ at }) => fixed(at, 4)) } })
    if (differ(on.map(({ color }) => color), 8)) piece.lost.push('changes its color as it plays, and is handed over as it is at its strongest: change it from a script')
  }
  for (const { piece, moments } of effects) {
    piece.shown = spans(moments.map(({ there }) => there), every, seconds)
    if (piece.shown && !piece.shown.length) piece.lost.push('is never seen in play')
    if (piece.fate !== 'rebuilt') continue
    // It is handed over as it is when it first shows, because until then it may be anywhere, and as strong as it ever is.
    const start = Math.max(0, moments.findIndex(({ there }) => there)), first = moments[start], on = moments.filter(({ there }) => there), top = on.reduce((most, each) => (each.power > most.power ? each : most), first), swarm = SWARM.includes(piece.as)
    if (start) stage.seek(start * every)
    piece.box = { ...measured(piece, pieces), ...(top.color && !piece.set.Color ? { color: top.color } : {}) }
    const points = marks(piece, first.at).map((point) => new THREE.Vector3(...point)), back = first.at.clone().invert(), rows = [], way = []
    let stretched = sizeless(first.at)
    if (!stretched) for (const [i, { at, there }] of moments.entries()) {
      const here = i < start ? first.at : at, gone = went(back, here, rows.at(-1)?.slice(3))
      now.multiplyMatrices(here, back)
      const moved = points.map((point) => point.clone().applyMatrix4(now).toArray())
      rows.push([...fixed([...moved[0], ...gone.turn], 4)])
      if (there) { way.push(moved.flat()); stretched ||= gone.stretched }
    }
    if (way.length && differ(way, 0.002)) Object.assign(piece, { moves: true, motion: { every: step, frames: differ(rows.map((row) => row.slice(3)), 0.0005) ? rows : rows.map((row) => row.slice(0, 3)) } })
    // The particles of a burst are born together, so what fades there is each of them, and their Transparency says that.
    const swells = !(swarm && piece.set.Enabled === false) && differ(on.map(({ power }) => [power]), LIT * top.power)
    if (swells && ['Fire', 'Sparkles'].includes(piece.as)) piece.lost.push(`fades as it plays, and a ${piece.as} has nothing that says how strong it is: declare it as a ParticleEmitter`)
    else if (swells) piece.strength = { every: step, values: fixed(moments.map(({ power }) => Math.min(1, power / top.power)), 3) }
    if (differ(on.filter(({ power }) => power > LIT * top.power).map(({ tint }) => tint), 8)) piece.lost.push('changes its color as it plays, and is handed over as it is at its strongest: change it from a script')
    if (on.some(({ shape }) => shape !== first.shape)) piece.lost.push('changes its shape as it plays, and is handed over with the one it has at first: change it from a script')
    if (stretched && !swarm) piece.lost.push('changes size as it plays, and is handed over with one: change it from a script')
    piece.slides = on.some(({ slid }) => slid !== first.slid)
    if (piece.slides && ['Beam', 'Trail'].includes(piece.as) && !('TextureSpeed' in piece.set)) piece.lost.push('slides its picture along as it plays: say how fast with TextureSpeed in set')
  }
  stage.seek(0)
  for (const { piece, on } of inside) {
    const [what, them, each] = on.size === 1 ? ['a light', 'it', 'it'] : [`${on.size} lights`, 'them', 'each one']
    if (on.size) piece.lost.push(`has ${what} inside it, and the look depends on ${them}: declare ${each} with stage.rebuilt, or with stage.context when it is only there to see by`)
  }
}
