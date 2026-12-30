// The mockup, live, for a person to look at: play it, look around it, and see what is left of it once it crosses into Roblox.
import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { own, seen } from './carry.js'
import { loadScene } from './page.js'
import { NAMES, settled, steady } from './render.js'
import { Stage, VIEWS } from './stage.js'

const FATES = {
  rig: ['Rigged character', piece => piece.rig.action ? 'Plays ' + piece.rig.action : 'Rest pose'],
  imports: ['Comes over as a file', () => 'Imported as a mesh'],
  flipbook: ['Comes over as a flipbook', ({ book: { columns, rows } }) => `${columns * rows} ${columns * rows === 1 ? 'frame' : 'frames'} for a ParticleEmitter`],
  rebuilt: ['Rebuilt in Studio', ({ as }) => as],
  target_only: ['Only in the mockup', ({ stand_in }) => `Instead: ${stand_in}`],
  context: ['Here for scale', () => ''],
}

function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props)
  for (const [key, value] of Object.entries(props)) if (key.startsWith('aria-')) node.setAttribute(key, value)
  node.append(...children)
  return node
}

/** A row of buttons of which one is on. */
function choice(label, options, pick) {
  const buttons = Object.entries(options).map(([value, words]) => el('button', { type: 'button', textContent: words, value, onclick: () => pick(value) }))
  const group = el('div', { className: 'choice', role: 'group', 'aria-label': label }, ...buttons)
  group.show = (value) => { for (const button of buttons) button.setAttribute('aria-pressed', String(button.value === value)) }
  return group
}

export default async function live({ config, beside }) {
  steady(config.seed)
  document.getElementById('view').textContent = 'Building the scene'
  await new Promise((resolve) => setTimeout(resolve, 30)) // so that the words are on the screen before the work begins
  const wait = settled(), stage = new Stage(config), canvas = stage.renderer.domElement
  await stage.build(await loadScene())
  await wait()

  const now = { t: 0, shot: 'play', view: 'target', playing: !matchMedia('(prefers-reduced-motion: reduce)').matches, speed: 1, around: false, lowest: -Infinity }
  const eye = new THREE.PerspectiveCamera(), controls = new OrbitControls(eye, canvas), status = el('p', { className: 'status', role: 'status' })
  controls.addEventListener('start', () => {
    if (!now.around) take(stage.camera.getWorldDirection(new THREE.Vector3())) // from where the scene has it at this moment
    now.around = true
    back.hidden = false
  })

  const views = choice('What to show', NAMES, async (view) => {
    if (view === 'carries' && !now.ready) {
      status.textContent = 'Working out what carries over'
      await new Promise((resolve) => setTimeout(resolve, 30))
      await stage.prepare()
      now.ready = true
      status.textContent = ''
      list()
    }
    now.view = view
    views.show(view)
  })
  const shots = choice('Where to look from', Object.fromEntries(Object.keys(config.shots).map((name) => [name, name === 'play' ? 'Gameplay camera' : name[0].toUpperCase() + name.slice(1).replace(/[_-]/g, ' ')])), from)
  function from(shot) {
    now.shot = shot
    shots.show(shot)
    settle()
  }
  const back = el('button', { type: 'button', textContent: 'Back to the shot', hidden: true, onclick: () => settle() })
  const play = el('button', { type: 'button', className: 'play', onclick: () => { now.playing = !now.playing; label() } })
  const slow = el('button', { type: 'button', textContent: 'Slow motion', 'aria-pressed': 'false', onclick: () => { now.speed = now.speed === 1 ? 0.25 : 1; slow.setAttribute('aria-pressed', String(now.speed < 1)) } })
  const time = el('input', { type: 'range', min: 0, max: config.seconds, step: 1 / config.fps, value: 0, 'aria-label': 'Time', oninput: () => { now.t = Number(time.value); now.playing = false; label() } })
  const clock = el('output', { className: 'clock' })
  const label = () => { play.textContent = now.playing ? 'Pause' : 'Play' }

  const clip = beside?.kind === 'clip', theirs = beside && el(clip ? 'video' : 'img', { src: '/reference', muted: true, playsInline: true, alt: 'The reference' })
  // A browser on a Mac shows a clip a tenth brighter than its own pixels, and beside the mockup that is a difference nobody made. Drawn on a canvas it has its own colors.
  const screen = clip && el('canvas', { role: 'img', 'aria-label': 'The reference' }), pen = clip && screen.getContext('2d')
  const pictures = el('div', { className: 'pictures' }, el('figure', {}, canvas, el('figcaption', { textContent: 'Mockup' })))
  const compare = beside && el('button', { type: 'button', textContent: 'Show the reference', 'aria-pressed': 'false', onclick: () => {
    const on = compare.getAttribute('aria-pressed') !== 'true'
    compare.setAttribute('aria-pressed', String(on))
    pictures.classList.toggle('two', on)
    if (!on) return theirsBox.remove()
    pictures.prepend(theirsBox)
    from(config.reference.shot ?? 'play')
  } })
  const theirsBox = beside && el('figure', {}, ...(clip ? [screen] : []), theirs, el('figcaption', { textContent: 'Reference' }))
  theirs?.addEventListener('error', () => theirsBox.replaceChildren(el('p', { className: 'status', textContent: `This browser cannot show ${beside.name}. Save it as ${clip ? 'an MP4' : 'a PNG'} to see it here.` })))

  const pieces = el('aside', { 'aria-label': 'Where each piece goes' })
  function list() {
    pieces.replaceChildren(...Object.entries(FATES).flatMap(([fate, [title, says]]) => {
      const own = stage.pieces.filter((piece) => piece.fate === fate)
      return own.length ? [el('h2', { textContent: title }), el('ul', {}, ...own.map((piece) => el('li', {}, el('strong', { textContent: piece.name }), el('span', { textContent: says(piece) }),
        ...(piece.only ? [el('span', { textContent: 'A stand in. The target look does not show it.' })] : []), ...[...piece.blocked, ...piece.lost].map((words) => el('span', { className: 'lost', textContent: words })))))] : []
    }))
  }

  document.getElementById('view').replaceChildren(
    el('header', {}, el('h1', { textContent: config.title }), views, shots, ...(compare ? [compare] : [])),
    el('section', { className: 'show' }, pictures, el('div', { className: 'bar' }, play, slow, time, clock, back), status), pieces)

  /** How high the ground is under the shot's camera, or else under what it looks at. Where there is none, a person can look from below. */
  function ground() {
    const under = (point, fates) => {
      const meshes = stage.pieces.filter(({ fate, object }) => object && fates.includes(fate)).flatMap(({ object }) => own(object, stage.pieces)).filter((each) => each.isMesh && seen(each))
      return new THREE.Raycaster(point, new THREE.Vector3(0, -1, 0)).intersectObjects(meshes, false).map((hit) => hit.point.y)
    }
    return under(stage.camera.position, ['context', 'imports'])[0] ?? under(new THREE.Vector3(...config.shots[now.shot].look_at), ['context']).at(-1) ?? -Infinity
  }
  /** Stop the turn where the camera would go under the ground. Returns how low it can go, from what it turns round. */
  function level() {
    const low = now.lowest - controls.target.y
    controls.maxPolarAngle = Math.acos(THREE.MathUtils.clamp(low / controls.getDistance(), -1, 1))
    return low
  }
  /** Where the person looks from. */
  function look(camera) {
    const low = level(), from = eye.position.clone().sub(controls.target)
    camera.position.copy(eye.position)
    camera.quaternion.copy(eye.quaternion)
    if (from.y >= low) return
    // This one step went past the stop. It is taken back along the way it came, as far away as before.
    from.setY(0).setLength(Math.sqrt(Math.max(0, eye.position.distanceToSquared(controls.target) - low * low))).setY(low)
    camera.position.copy(controls.target).add(from)
    camera.lookAt(controls.target)
  }
  /** Give the shot's camera to the person, turning round what is straight ahead of it. */
  function take(ahead) {
    now.lowest = Math.min(ground() + 0.2, stage.camera.position.y)
    eye.position.copy(stage.camera.position)
    eye.quaternion.copy(stage.camera.quaternion)
    eye.updateMatrix()
    controls.target.copy(eye.position).addScaledVector(ahead, Math.max(1, eye.position.distanceTo(new THREE.Vector3(...config.shots[now.shot].look_at))))
    level()
  }
  function settle() {
    now.around = false
    back.hidden = true
  }
  views.show('target')
  shots.show('play')
  label()
  list()
  settle()

  let last = performance.now()
  requestAnimationFrame(function frame(at) {
    if (now.playing) now.t = (now.t + now.speed * Math.min(0.1, Math.max(0, at - last) / 1000)) % config.seconds
    last = at
    stage.draw(now.t, now.shot, now.view, now.around ? look : undefined)
    time.value = now.t
    clock.textContent = `${now.t.toFixed(2)} s`
    if (clip && theirs.isConnected && theirs.readyState > 1) {
      const want = Math.min((config.reference.start ?? 0) + now.t, theirs.duration - 0.01)
      theirs.playbackRate = now.speed
      if (theirs.paused === now.playing) now.playing ? theirs.play().catch(() => {}) : theirs.pause()
      if (Math.abs(theirs.currentTime - want) > (now.playing ? 0.15 * now.speed : 0.02) && !theirs.seeking) theirs.currentTime = want
      if (screen.width !== theirs.videoWidth || screen.height !== theirs.videoHeight) Object.assign(screen, { width: theirs.videoWidth, height: theirs.videoHeight })
      pen.drawImage(theirs, 0, 0)
    }
    requestAnimationFrame(frame)
  })
}
export { VIEWS }
