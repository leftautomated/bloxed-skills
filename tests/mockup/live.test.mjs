// The live page, driven the way a person uses it. No packages: the browser's own debugging socket is enough.
import assert from 'node:assert/strict'
import { execFileSync, spawn } from 'node:child_process'
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { after, before, test } from 'node:test'
import { fileURLToPath } from 'node:url'

const scripts = fileURLToPath(new URL('../../bloxed/scripts', import.meta.url)), tool = join(scripts, 'mockup.py')
const python = (code) => JSON.parse(execFileSync('python3', ['-B', '-c', `import json, sys; sys.path.insert(0, ${JSON.stringify(scripts)}); import mockup\n${code}`], { encoding: 'utf8' }))
let found
try { found = python('path, flags = mockup.find_browsers()[0]; print(json.dumps([path, *flags]))') } catch { found = null }
const skip = !found && !process.env.CI && 'needs a Chromium browser'

const home = mkdtempSync(join(tmpdir(), 'live-')), folder = join(home, 'rune-stone'), children = []
let page

function said(child, stream, pattern) {
  return new Promise((resolve, reject) => {
    let words = ''
    child[stream].on('data', (data) => { words += data; const match = words.match(pattern); if (match) resolve(match) })
    child.on('exit', () => reject(new Error(`stopped early: ${words}`)))
  })
}

async function open(address) {
  const gl = process.env.MOCKUP_SOFTWARE || process.platform !== 'darwin' ? ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] : ['--use-angle=metal', '--enable-gpu']
  const browser = spawn(found[0], [...found.slice(1), ...gl, ...(process.getuid?.() === 0 ? ['--no-sandbox'] : []), '--disable-dev-shm-usage', '--no-first-run', '--remote-debugging-port=0', `--user-data-dir=${join(home, 'profile')}`, 'about:blank'], { stdio: ['ignore', 'ignore', 'pipe'] })
  children.push(browser)
  const [, socket] = await said(browser, 'stderr', /DevTools listening on (ws:\S+)/), line = new WebSocket(socket), waiting = new Map()
  await new Promise((resolve, reject) => { line.onopen = resolve; line.onerror = reject })
  let count = 0, session
  line.onmessage = ({ data }) => { const { id, result, error } = JSON.parse(data); if (!waiting.has(id)) return; const [resolve, reject] = waiting.get(id); waiting.delete(id); error ? reject(new Error(error.message)) : resolve(result) }
  const send = (method, params = {}) => new Promise((resolve, reject) => { waiting.set(++count, [resolve, reject]); line.send(JSON.stringify({ id: count, method, params, sessionId: session })) })
  const { targetId } = await send('Target.createTarget', { url: 'about:blank' })
  session = (await send('Target.attachToTarget', { targetId, flatten: true })).sessionId
  const size = (width, height) => send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: false })
  const read = async (code) => { const { result, exceptionDetails } = await send('Runtime.evaluate', { expression: code, awaitPromise: true, returnByValue: true }); if (exceptionDetails) throw new Error(exceptionDetails.exception?.description ?? exceptionDetails.text); return result.value }
  const until = async (code, what = code) => { for (const stop = Date.now() + 20000; Date.now() < stop;) { if (await read(code)) return; await new Promise((resolve) => setTimeout(resolve, 50)) } throw new Error(`never happened: ${what}. The page says: ${await read('document.body.innerText')}`) }
  const press = (name) => read(`(() => { const b = [...document.querySelectorAll('button')].find((each) => each.textContent === ${JSON.stringify(name)}); if (!b) throw new Error(${JSON.stringify(`no button says ${name}`)}); b.click() })()`)
  const box = () => read(`(() => { const { x, y, width, height } = document.querySelector('canvas').getBoundingClientRect(); return { x, y, width, height } })()`)
  const load = async () => { await send('Page.navigate', { url: 'about:blank' }); await send('Page.navigate', { url: address }); await until(`(() => { const c = document.querySelector('canvas'); return c?.width === 1280 })()`, 'the page opened') }
  const mouse = async (type, dx = 0, dy = 0) => { const { x, y } = await box(); await send('Input.dispatchMouseEvent', { type, x: x + 200 + dx, y: y + 200 + dy, button: 'left', buttons: 1, clickCount: 1 }) }
  await size(1280, 800)
  await load()
  return { send, size, read, until, press, box, load, mouse, close: () => line.close() }
}

before(async () => {
  if (skip) return
  execFileSync('python3', ['-B', tool, 'new', folder])
  mkdirSync(join(folder, 'reference'))
  execFileSync('python3', ['-B', '-c', `import sys; sys.path.insert(0, ${JSON.stringify(fileURLToPath(new URL('.', import.meta.url)))}); import fixtures; open(sys.argv[1], 'wb').write(fixtures.png(320, 180))`, join(folder, 'reference', 'theirs.png')])
  const scene = join(folder, 'scene.js'), end = '  stage.figure([4.6, 0, 1.2])\n'
  assert.ok(readFileSync(scene, 'utf8').includes(end))
  writeFileSync(scene, readFileSync(scene, 'utf8').replace(end, `${end}  stage.imports('plain block', new THREE.Mesh(new THREE.BoxGeometry(), new THREE.MeshStandardMaterial()), { only: 'carries' })\n`))
  const config = python(`print(open(${JSON.stringify(join(folder, 'mockup.json'))}).read())`)
  writeFileSync(join(folder, 'mockup.json'), JSON.stringify({ ...config, reference: { about: 'a plain card', file: 'reference/theirs.png', shot: 'close' } }))
  const server = spawn('python3', ['-B', tool, 'serve', folder, ...(process.env.MOCKUP_THREE ? ['--three', process.env.MOCKUP_THREE] : [])], { stdio: ['ignore', 'pipe', 'inherit'] })
  children.push(server)
  page = await open((await said(server, 'stdout', /http:\/\/\S+/))[0])
})

after(() => {
  page?.close()
  for (const child of children) child.kill()
  rmSync(home, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 })
})

const shown = (words) => `document.body.innerText.includes(${JSON.stringify(words)})`
const FRAME = 'await new Promise(requestAnimationFrame); await new Promise(requestAnimationFrame);'
const picture = () => page.read(`(async () => { ${FRAME} return document.querySelector('canvas').toDataURL() })()`)
const change = (name, how) => { const path = join(folder, name); writeFileSync(path, how(readFileSync(path, 'utf8'))) }
const settings = (more) => change('mockup.json', (text) => JSON.stringify({ ...JSON.parse(text), ...more }))

test('it names each piece and says where it goes', { skip }, async () => {
  for (const words of ['Rune stone', 'Comes over as a file', 'Comes over as a flipbook', 'Rebuilt in Studio', 'PointLight', 'Only in the mockup', 'player']) assert.ok(await page.read(shown(words)), words)
})

test('a stand in is called one, and nothing else is', { skip }, async () => {
  const names = await page.read(`[...document.querySelectorAll('aside li')].filter((each) => each.textContent.includes('A stand in. The target look does not show it.')).map((each) => each.querySelector('strong').textContent)`)
  assert.deepEqual(names, ['plain block'])
})

test('the camera buttons do not read as the play button', { skip }, async () => {
  await page.press('Gameplay camera')
  await page.press('Pause')
  await page.until(shown('Play'))
})

test('what carries over is a different picture', { skip }, async () => {
  const target = await picture()
  await page.press('What carries over')
  await page.until(`document.querySelector('[value=carries]').getAttribute('aria-pressed') === 'true'`, 'it switched')
  assert.notEqual(await picture(), target)
  await page.press('Target look')
  assert.equal(await picture(), target, 'and the target look comes back as it was')
})

test('dragging looks around it and one press goes back', { skip }, async () => {
  const back = `!!document.querySelector('.bar button:last-child')?.offsetWidth`
  assert.equal(await page.read(back), false)
  await page.mouse('mousePressed')
  for (const dx of [30, 60, 90]) await page.mouse('mouseMoved', dx)
  await page.mouse('mouseReleased', 90)
  await page.until(back, 'a way back appeared')
  await page.press('Back to the shot')
  assert.equal(await page.read(back), false)
})

test('the reference opens beside it', { skip }, async () => {
  await page.press('Show the reference')
  await page.until(`document.querySelector('figure img')?.naturalWidth === 320`, 'the reference loaded')
  const [theirs, ours] = await page.read(`[...document.querySelectorAll('figure')].map((each) => each.getBoundingClientRect().left)`)
  assert.ok(theirs < ours, 'the reference sits on the left')
  assert.equal(await page.read(`document.querySelector('[value=close]').getAttribute('aria-pressed')`), 'true', 'the mockup shows the shot that the reference belongs to')
})

test('it still works at any width, with a long name and six places to look from', { skip }, async () => {
  const from = { position: [0, 4, 14], look_at: [0, 3, 0] }
  settings({ title: 'Lantern_on_a_hooked_post_with_a_very_long_name', shots: Object.fromEntries(['play', 'close', 'from_above', 'plain_light', 'other_side', 'far_away'].map((name) => [name, from])) })
  await page.load()
  assert.ok(await page.read(shown('Plain light')))
  for (const [width, height] of [[320, 640], [390, 844], [411, 900], [768, 1024], [1023, 700], [1441, 900], [1280, 800]]) {
    await page.size(width, height)
    await page.until(`innerWidth === ${width}`)
    // A reason to stop is held back for a moment before it is shown.
    await new Promise((resolve) => setTimeout(resolve, 300))
    assert.ok(await page.read(`!!document.querySelector('.play')`), `at ${width} wide the page only says: ${await page.read('document.body.innerText')}`)
    assert.equal(await page.read('document.documentElement.scrollWidth - document.documentElement.clientWidth'), 0, `at ${width} wide something runs off the side`)
    const box = await page.box()
    assert.ok(Math.abs(box.width / box.height - 16 / 9) < 0.02, `at ${width} wide the picture is ${box.width} x ${box.height}`)
  }
})

test('a clip the browser cannot play says so, by its name', { skip }, async () => {
  writeFileSync(join(folder, 'reference', 'old camera.avi'), 'RIFF')
  settings({ reference: { about: 'an old clip', file: 'reference/old camera.avi' } })
  await page.load()
  await page.press('Show the reference')
  await page.until(`document.querySelector('figure')?.innerText.includes('old camera.avi')`, 'it says which clip')
})

test('looking round keeps what turns to the camera turned to it, and pressing alone moves nothing', { skip }, async () => {
  writeFileSync(join(folder, 'scene.js'), `export default function build({ THREE, stage, camera }) {
  const disc = new THREE.Mesh(new THREE.CircleGeometry(1.5, 64), new THREE.MeshBasicMaterial({ color: '#ff0000' }))
  disc.position.y = 3
  stage.targetOnly('disc', disc, { standIn: 'nothing' })
  const post = new THREE.Mesh(new THREE.BoxGeometry(1, 3, 1), new THREE.MeshBasicMaterial({ color: '#0040ff' }))
  post.position.set(3, 1.5, 2)
  stage.context('post', post)
  return () => { camera.position.x += 5; camera.lookAt(0, 3, 0); disc.quaternion.copy(camera.quaternion) }
}`)
  const wide = () => page.read(`(async () => { ${FRAME}
    const from = document.querySelector('canvas'), copy = new OffscreenCanvas(from.width, from.height), pen = copy.getContext('2d'); pen.drawImage(from, 0, 0)
    const { data } = pen.getImageData(0, 0, copy.width, copy.height), across = []
    for (let i = 0; i < data.length; i += 4) if (data[i] > 200 && data[i + 1] < 90) across.push((i / 4) % copy.width)
    return across.length && across.reduce((most, x) => Math.max(most, x)) - across.reduce((least, x) => Math.min(least, x)) })()`)
  await page.load()
  const [before, across] = [await picture(), await wide()]
  assert.ok(across > 60, `the disc is ${across} pixels wide`)
  await page.mouse('mousePressed')
  assert.ok(await picture() === before, 'pressing moved the camera')
  for (const dx of [60, 120, 180, 240]) await page.mouse('mouseMoved', dx)
  await page.mouse('mouseReleased', 240)
  assert.ok(await picture() !== before, 'dragging did nothing')
  const now = await wide()
  assert.ok(Math.abs(now - across) < across * 0.05, `the disc was ${across} pixels wide and is now ${now}`)
})

/** A scene with a ground that is red from above and blue from below, and a white ball to go round. */
const ball = (ground, high = 3) => `export default function build({ THREE, stage }) {
  const ground = new THREE.Group(), ball = new THREE.Mesh(new THREE.SphereGeometry(1, 48, 24), new THREE.MeshBasicMaterial({ color: '#ffffff' }))
  for (const [color, turn] of [['#ff0000', -1], ['#0040ff', 1]]) {
    const side = new THREE.Mesh(new THREE.CircleGeometry(60, 48), new THREE.MeshBasicMaterial({ color }))
    side.rotation.x = (turn * Math.PI) / 2
    ground.add(side)
  }
  ground.position.set(${ground ?? '0, 0, 0'})
  ball.position.y = ${high}
  stage.imports('ball', ball)
  ${ground ? "stage.context('ground', ground)" : ''}
}`
const seen = () => page.read(`(async () => { ${FRAME}
  const from = document.querySelector('canvas'), copy = new OffscreenCanvas(from.width, from.height), pen = copy.getContext('2d'); pen.drawImage(from, 0, 0)
  const { data } = pen.getImageData(0, 0, copy.width, copy.height), found = { above: 0, below: 0, ball: 0 }
  for (let i = 0; i < data.length; i += 4) { if (data[i] > 200 && data[i + 2] < 90) found.above++; if (data[i + 2] > 200 && data[i] < 90) found.below++; if (data[i] > 200 && data[i + 2] > 200) found.ball++ }
  return found })()`)
async function drag(...steps) {
  const start = await picture()
  await page.mouse('mousePressed')
  for (const dy of steps) await page.mouse('mouseMoved', 0, dy)
  await page.mouse('mouseReleased', 0, steps.at(-1))
  assert.ok(await picture() !== start, 'dragging did nothing')
}
/** Dragging up takes the camera down. It ends well past the ground, where there is one. */
const lower = () => drag(-40, -80, -120, -160, -200, -240, -300)

for (const [name, ground, high] of [['at 0', '0, 0, 0', 3], ['far above 0', '0, 40, 0', 43], ['far below 0', '0, -40, 0', -37], ['that does not reach the camera', '0, 0, -55', 3]]) {
  test(`looking round stops at a ground ${name}, as far away as before`, { skip }, async () => {
    writeFileSync(join(folder, 'scene.js'), ball(ground, high))
    settings({ shots: { play: { position: [0, high + 1, 14], look_at: [0, high, 0] } } })
    await page.load()
    const before = await seen()
    assert.ok(before.above > 1000 && !before.below && before.ball > 500, JSON.stringify(before))
    await lower()
    const after = await seen()
    assert.equal(after.below, 0, 'the ground is seen from below')
    assert.ok(after.above < before.above, `the camera went down: ${JSON.stringify([before, after])}`)
    assert.ok(Math.abs(after.ball / before.ball - 1) < 0.08, `the ball was ${before.ball} pixels and is ${after.ball}`)
    await drag(20, 40) // up again, from where it stopped and not from where the hand went
    assert.ok((await seen()).above > after.above, 'it hangs at the ground')
  })
}

test('one long step back from the ground does not end below it', { skip }, async () => {
  writeFileSync(join(folder, 'scene.js'), ball('0, 0, 0'))
  settings({ shots: { play: { position: [0, 4, 14], look_at: [0, 3, 0] } } })
  await page.load()
  await lower()
  const near = await seen(), { x, y } = await page.box()
  await page.send('Input.dispatchMouseEvent', { type: 'mouseWheel', x: x + 200, y: y + 200, deltaX: 0, deltaY: 600 })
  const far = await seen()
  assert.ok(far.ball < near.ball * 0.8, `it went no further away: ${JSON.stringify([near, far])}`)
  assert.equal(far.below, 0, 'the ground is seen from below')
})

test('what floats in the air can be looked at from below', { skip }, async () => {
  writeFileSync(join(folder, 'scene.js'), `export default function build({ THREE, stage }) {
  const box = new THREE.Mesh(new THREE.BoxGeometry(3, 3, 3), ['#808080', '#808080', '#808080', '#0040ff', '#808080', '#808080'].map((color) => new THREE.MeshBasicMaterial({ color })))
  box.position.y = 1
  stage.imports('box', box)
}`)
  settings({ shots: { play: { position: [0, 3, 14], look_at: [0, 1, 0] } } })
  await page.load()
  assert.equal((await seen()).below, 0)
  await lower()
  assert.ok((await seen()).below > 1000, 'its underside does not show')
})

test('points are as large in any window as in the pictures that are handed over', { skip }, async () => {
  writeFileSync(join(folder, 'scene.js'), `export default function build({ THREE, stage }) {
  const places = Array.from({ length: 40 }, (_, i) => [(i % 8) - 3.5, 1 + Math.floor(i / 8), 0]).flat()
  stage.targetOnly('sparks', new THREE.Points(new THREE.BufferGeometry().setAttribute('position', new THREE.Float32BufferAttribute(places, 3)), new THREE.ShaderMaterial({
    vertexShader: 'void main() { vec4 at = modelViewMatrix * vec4(position, 1.0); gl_PointSize = 150.0 / -at.z; gl_Position = projectionMatrix * at; }', fragmentShader: 'void main() { gl_FragColor = vec4(1.0); }' })), { standIn: 'nothing' })
}`)
  const share = async () => (await seen()).ball / await page.read(`(({ width, height }) => width * height)(document.querySelector('canvas'))`), found = []
  for (const size of [[1280, 800], [820, 1000], [1920, 1080]]) {
    await page.size(...size)
    await page.load()
    found.push(await share())
  }
  await page.size(1280, 800)
  assert.ok(found[0] > 0.002, `the sparks are ${found[0]} of the picture`)
  assert.deepEqual(found, [found[0], found[0], found[0]])
})

test('slow motion plays at a quarter of the speed', { skip }, async () => {
  settings({ seconds: 20 })
  await page.load()
  // A frame moves the clock by a tenth of a second at most, so on a computer that draws fewer than ten a second it falls behind a real one. This counts as it does.
  const ran = () => page.read(`new Promise((resolve) => {
    const clock = () => parseFloat(document.querySelector('.clock').textContent)
    let began, last, due = 0
    requestAnimationFrame(function frame(at) {
      if (last === undefined) began = clock()
      else due += Math.min(0.1, (at - last) / 1000)
      last = at
      if (due < 1) requestAnimationFrame(frame)
      else resolve((clock() - began) / due)
    })
  })`)
  const usual = await ran()
  await page.press('Slow motion')
  assert.equal(await page.read(`document.querySelector('.bar [aria-pressed=true]')?.textContent`), 'Slow motion')
  const slow = await ran()
  assert.ok(Math.abs(usual - 1) < 0.05 && Math.abs(slow - 0.25) < 0.05, `it ran at ${usual} and then at ${slow}`)
})

test('it says that it is building the scene, and counts one frame as one', { skip }, async () => {
  writeFileSync(join(folder, 'scene.js'), `export default async function build({ THREE, stage }) {
  await new Promise((resolve) => setTimeout(resolve, 1500))
  stage.flipbook('halo', new THREE.Mesh(new THREE.CircleGeometry(1, 32), new THREE.MeshBasicMaterial({ color: '#ffcc66' })), { size: [3, 3], center: [0, 3, 0], seconds: 1, columns: 1, rows: 1 })
}`)
  const loading = page.load()
  await page.until(shown('Building the scene'))
  await loading
  await page.until(shown('1 frame for a ParticleEmitter'))
})

test('a clip beside it shows its own colors, and plays along', { skip: skip || !python('print(json.dumps(bool(mockup.ffmpeg())))') && 'needs ffmpeg' }, async () => {
  const clip = join(folder, 'reference', 'theirs.mp4')
  execFileSync(python('print(json.dumps(mockup.ffmpeg()))'), ['-v', 'error', '-y', '-f', 'lavfi', '-i', "color=0x5a3c28:s=320x180:r=24:d=4,format=rgb24,geq=r='90+T*20':g=60:b=40", '-vf', 'scale=out_color_matrix=bt709:out_range=tv,format=yuv420p',
    '-c:v', 'libx264', '-crf', '8', '-bsf:v', 'h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1', clip])
  settings({ seconds: 3, reference: { about: 'a brown card', file: 'reference/theirs.mp4', start: 1 } })
  await page.load()
  await page.press('Show the reference')
  const color = `(() => { const from = document.querySelector('figure canvas'), copy = new OffscreenCanvas(1, 1), pen = copy.getContext('2d'); if (from.width !== 320) return null; pen.drawImage(from, 0, 0, 1, 1); return [...pen.getImageData(0, 0, 1, 1).data].slice(0, 3) })()`
  await page.until(`(${color})?.[0] > 100`, 'the clip plays')
  for (const speed of [0.25, 1]) {
    await page.press('Slow motion')
    await page.until(`document.querySelector('figure video').playbackRate === ${speed}`, `the clip plays at ${speed} of its speed, like the mockup`)
  }
  await page.press('Pause')
  await page.until(`document.querySelector('figure video').paused`)
  await new Promise((resolve) => setTimeout(resolve, 300))
  const [red, green, blue] = await page.read(color), at = await page.read(`parseFloat(document.querySelector('.clock').textContent)`)
  assert.ok(Math.abs(red - (90 + 20 * (at + 1))) < 5, `at ${at} s, which is a second later in the clip, its red is ${red}`)
  assert.ok(Math.abs(green - 60) < 5 && Math.abs(blue - 40) < 5, `${green} ${blue}`)
  assert.equal(await page.read(`document.querySelector('figure video').getBoundingClientRect().width > 2`), false, 'the video itself shows, and a Mac shows that a tenth brighter')
})
