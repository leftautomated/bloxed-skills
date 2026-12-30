// Everything a render leaves behind: stills and clips of both views, the model, the flipbooks and a report of what was found.
import * as THREE from 'three'
import { exportModel, exportPictures, names, own, seen, slug } from './carry.js'
import { glitches, gray, share } from './measure.js'
import { fail, loadScene, missing, post, reasons } from './page.js'
import { png } from './pictures.js'
import { seeded, Stage, VIEWS } from './stage.js'

const say = (words) => post('say', words)
const blob = (canvas) => (canvas.convertToBlob ? canvas.convertToBlob({ type: 'image/png' }) : new Promise((resolve) => canvas.toBlob(resolve, 'image/png')))
export const NAMES = { target: 'Target look', carries: 'What carries over' }

/** Files a scene asks for without waiting have to arrive before anything is drawn. */
export function settled() {
  const manager = THREE.DefaultLoadingManager
  let busy = false
  manager.onStart = () => { busy = true }
  manager.onLoad = () => { busy = false }
  manager.onError = (url) => fail(missing(url), 3)
  return async () => { while (busy && !reasons.length) await new Promise((resolve) => setTimeout(resolve, 20)) }
}

/** The same chance every time, for the scene and for everything Three.js does with it. */
export function steady(seed) {
  Math.random = seeded(seed ?? 1)
}

/** Pictures in rows with a line of words above each, for looking at them together. */
export function board(rows, titles, cell) {
  const wide = titles.length * cell + (titles.length + 1) * 12, tall = rows.map((row) => Math.round((cell * row.pictures[0].height) / row.pictures[0].width))
  const canvas = new OffscreenCanvas(wide, tall.reduce((sum, height) => sum + height + 46, 12)), pen = canvas.getContext('2d')
  pen.fillStyle = '#111418'
  pen.fillRect(0, 0, canvas.width, canvas.height)
  pen.font = '20px system-ui, sans-serif'
  let y = 12
  rows.forEach((row, i) => {
    row.pictures.forEach((picture, k) => {
      const x = 12 + k * (cell + 12)
      pen.fillStyle = '#e8eaee'
      pen.fillText(`${titles[k]}, ${row.words}`, x, y + 22, cell)
      pen.drawImage(picture, x, y + 34, cell, tall[i])
    })
    y += tall[i] + 46
  })
  return canvas
}

/** Where a shot's camera stands, for Studio: as mockup.json has it, unless the scene moves it. `up` is there when it leans, or looks straight up or down. */
function camera(stage, name) {
  const { stills, seconds } = stage.config, shot = stage.config.shots[name], near = (a, b) => a.every((v, i) => Math.abs(v - b[i]) < 0.001), round = (point) => point.toArray().map((v) => Number(v.toFixed(3)))
  const from = new THREE.Vector3(...shot.position), toward = new THREE.Vector3(...shot.look_at).sub(from).normalize().toArray()
  const at = (t) => {
    stage.seek(t, name)
    const { position, fov, quaternion } = stage.camera, [right, up, back] = [0, 1, 2].map((i) => new THREE.Vector3().setComponent(i, 1).applyQuaternion(quaternion)), ahead = back.negate()
    const aimed = near(position.toArray(), shot.position) && near(ahead.toArray(), toward), leans = Math.abs(right.y) > 0.001 || Math.abs(ahead.y) > 0.999
    return { fov: Number(fov.toFixed(3)), position: aimed ? shot.position : round(position), look_at: aimed ? shot.look_at : round(ahead.multiplyScalar(10).add(position)), ...(leans ? { up: round(up) } : {}) }
  }
  const first = at(0), words = JSON.stringify(first)
  const moves = Array.from({ length: 25 }, (_, i) => (seconds * i) / 24).some((t) => JSON.stringify(at(t)) !== words)
  // What lights only this shot, such as lamps to see the back by, is not in Studio.
  const lamps = new Set(stills.flatMap((t) => {
    stage.seek(t, name)
    return stage.pieces.filter(({ fate, object }) => fate === 'context' && own(object, stage.pieces).some((each) => each.isLight && seen(each) && each.intensity > 0)).map((piece) => piece.name)
  }))
  return { ...first, ...(moves ? { stills: stills.map((t) => ({ t, ...at(t) })) } : {}), ...(lamps.size ? { lamps: [...lamps] } : {}) }
}

/** What the report says about a piece. Where it is comes from the scene at 0 s, unless whoever drew it said so. */
function describe({ name, fate, as, set, note, stand_in, only, lost, blocked, rig, moves = false, motion, shown, strength, parts, sky, lamp, box, place }) {
  return { name, fate, as, set, note, stand_in, only, lost, blocked, rig, moves, motion, shown, strength, parts, sky, ...(lamp ?? box), ...place }
}

export default async function render({ config, clip }) {
  const warned = new Set()
  for (const level of ['warn', 'error']) { const own = console[level]; console[level] = (...words) => { warned.add(words.join(' ').slice(0, 300)); own(...words) } }
  steady(config.seed)
  await say('Building the scene')
  const wait = settled(), stage = new Stage(config), began = performance.now()
  await stage.build(await loadScene())
  await wait()
  const took = Math.round((performance.now() - began) / 1000)
  if (took > 20) await say(`Building the scene took ${took} seconds. Maps that scene.js paints pixel by pixel are the usual reason: paint them smaller while you work`)

  await say('Playing it through')
  // The same moment has to give the same picture, or no still, clip or comparison can be trusted.
  const once = new Map()
  let repeatable = true
  const again = (t) => { repeatable &&= share(once.get(t), stage.pixels(), 3) < 0.01 }
  for (const t of config.stills) { stage.draw(t); once.set(t, stage.pixels()) }
  for (let i = 0; i < 24; i++) stage.seek((config.seconds * i) / 24) // by now, whatever adds up from one picture to the next has moved
  await new Promise((resolve) => setTimeout(resolve, 60))
  for (const t of [...config.stills].reverse()) { stage.draw(t); again(t) }

  await stage.prepare(say)
  await wait()

  const rows = [], gap = {}
  await say('Drawing the stills')
  for (const shot of Object.keys(config.shots)) for (const t of config.stills) {
    const pictures = [], small = []
    for (const view of VIEWS) {
      stage.draw(t, shot, view)
      stage.inspect()
      if (shot === 'play' && view === 'target') again(t)
      await post(`save/stills/${shot}-${t}-${view}.png`, await blob(stage.renderer.domElement))
      pictures.push(await createImageBitmap(stage.renderer.domElement))
      small.push(stage.pixels(320))
    }
    gap[shot] = Math.max(gap[shot] ?? 0, Number(share(...small, 25).toFixed(1))) // a tenth of full brightness is plain to see
    rows.push({ words: `${shot} at ${t} s`, pictures })
  }
  await post('save/sheet.png', await blob(board(rows, VIEWS.map((view) => NAMES[view]), 640)))

  const odd = new Set()
  if (clip) for (const shot of config.clips) for (const view of VIEWS) {
    await say(`Filming ${shot}, ${NAMES[view].toLowerCase()}`)
    const frames = []
    for (let i = 0; i < Math.round(config.seconds * config.fps); i++) {
      stage.draw(i / config.fps, shot, view)
      stage.inspect()
      await post(`frame/${shot}-${view}`, await blob(stage.renderer.domElement))
      frames.push(gray(stage.pixels(240)))
    }
    for (const frame of glitches(frames)) odd.add(frame)
  }

  const save = (name, body) => post(`save/${name}`, body)
  await exportPictures(stage, save) // first, because a part is handed over with what is in its settings
  await exportModel(stage, save)
  const flipbooks = [], unique = names()
  for (const piece of stage.pieces.filter((each) => each.record)) {
    const file = `flipbooks/${unique(slug(piece.name))}.png`
    await post(`save/${file}`, await png(piece.sheet))
    flipbooks.push({ ...piece.record, file })
  }
  const gl = stage.renderer.getContext(), card = gl.getExtension('WEBGL_debug_renderer_info')
  return {
    schema: 1, three: THREE.REVISION, renderer: card ? gl.getParameter(card.UNMASKED_RENDERER_WEBGL) : 'an unnamed renderer', size: config.size, fps: config.fps, seconds: config.seconds,
    shots: Object.fromEntries(Object.keys(config.shots).map((name) => [name, camera(stage, name)])), pieces: stage.pieces.map(describe),
    undeclared: [...stage.missing].map(([name, count]) => (count > 1 ? `${count} of ${name}` : name)), repeatable, glitches: [...odd].sort((a, b) => a - b), flipbooks, gap, warnings: [...warned].slice(0, 10),
  }
}
