// What every page here shares: sending things back to the tool, and saying plainly what went wrong.
const token = document.querySelector('meta[name="mockup"]').content
export const reasons = []
export const live = !token // opened by a person, with nothing to report to

export async function post(path, body) {
  const reply = await fetch(`/${path}`, { method: 'POST', headers: { 'X-Mockup': token }, body })
  if (!reply.ok) throw new Error(`${path} could not be saved`)
}

/** What to say about a file that did not arrive. */
export function missing(url) {
  const name = decodeURIComponent(new URL(url, location).pathname).replace(/^\/mockup\//, '')
  return /^(reference|out|handoff|node_modules)\//i.test(name) ? `${name} is not part of the mockup, and nobody would notice if it changed: save the file beside scene.js` : `${name} could not be loaded`
}

function place(error) {
  const line = `${error?.stack ?? ''}`.split('\n').find((each) => each.includes('/mockup/'))
  const found = line?.match(/\/mockup\/([^?:]+):(\d+)/)
  return found ? ` (${found[1]}:${found[2]})` : ''
}

let telling
export function fail(error, weight = 1) {
  // A picture that does not load gives an event and no words.
  reasons.push({ weight, words: error instanceof Event ? (error.target?.src ? missing(error.target.src) : 'a file could not be loaded') : `${error?.message ?? error}${place(error)}` })
  // The clearest reason can arrive a moment after the first one.
  telling ??= setTimeout(() => {
    const words = reasons.sort((a, b) => b.weight - a.weight)[0].words
    if (live) document.getElementById('view').textContent = words
    else post('fail', words)
  }, 200)
}

addEventListener('error', ({ error, message, filename = '', lineno }) => {
  const file = filename.split('/mockup/')[1]
  fail(file && !place(error) ? `${message.replace(/^Uncaught /, '')} (${file.split('?')[0]}:${lineno})` : (error ?? message), 2)
})
addEventListener('unhandledrejection', (event) => fail(event.reason))
document.addEventListener('securitypolicyviolation', (event) => fail(`${event.blockedURI} is not in the mockup's folder, and nothing is loaded from anywhere else: save it in the folder first`, 3))

/** Import the scene. A file that does not parse only gives its line to a script tag, so ask one. */
export async function loadScene() {
  try {
    return (await import('/mockup/scene.js')).default
  } catch (error) {
    if (error instanceof SyntaxError) document.head.append(Object.assign(document.createElement('script'), { type: 'module', src: '/mockup/scene.js' }))
    throw error
  }
}
