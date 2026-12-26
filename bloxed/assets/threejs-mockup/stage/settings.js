// What a piece says about itself for Studio: its properties, and where it is. A script sets them there, so a value nobody could use stops here.
import * as THREE from 'three'

const COLORS = /^(Color3?|Ambient|OutdoorAmbient|ColorShift_(Top|Bottom)|FogColor|Decay|TintColor|EmissiveTint|WaterColor)$/
const PICTURES = /^(Texture(Content|I[dD])?|Image(Content)?|(Color|Normal|Roughness|Metalness)Map(Content)?|EmissiveMask(Content)?|Skybox(Bk|Dn|Ft|Lf|Rt|Up)|(Sun|Moon)TextureI[dD])$/ // as in mockup.py
const COUNTED = ['Rate', 'Lifetime', 'FlipbookFramerate'] // what the checks work with, so it cannot be text
const finite = (value) => typeof value === 'number' && Number.isFinite(value)
const numbers = (value) => Array.isArray(value) && value.length > 0 && value.every(finite)
const round = (value) => Number(value.toFixed(3))
export const hex = (color) => `#${color.getHexString(THREE.SRGBColorSpace)}`

/** Text made only of numbers, such as '5, 5', is the list it reads like. */
const listed = (text) => (/^[\s\d.,+\-[\]()]+$/.test(text) && text.includes(',') ? text.match(/[+-]?[\d.]+/g).map(Number) : text)

/** A color as '#rrggbb', from any of the ways a person writes one. Undefined when it is none. */
function color(given, stop) {
  const value = typeof given === 'string' ? listed(given.trim().toLowerCase()) : given
  if (value?.isColor) return hex(value)
  if (Number.isInteger(value) && value >= 0 && value <= 0xffffff) return hex(new THREE.Color(value))
  if (typeof value === 'string' && (value in THREE.Color.NAMES || /^(#([0-9a-f]{3}){1,2}|(rgb|hsl)\(.*\))$/.test(value))) return hex(new THREE.Color(value))
  if (!numbers(value) || value.length !== 3) return undefined
  if (value.some((v) => v < 0 || v > 255) || (value.some(Boolean) && Math.max(...value) <= 1)) stop(`is [${value}], and a color is three numbers from 0 to 255, or '#ffaa33'`)
  return `#${value.map((v) => Math.round(v).toString(16).padStart(2, '0')).join('')}`
}

/** [[time, value], ...] from 0 to 1, the only way Roblox takes one. */
function sequence(keys, stop) {
  const times = keys.map(([time]) => time)
  if (keys.length < 2 || times[0] !== 0 || times.at(-1) !== 1 || times.some((time, i) => time < (times[i - 1] ?? 0))) stop('is a list of [time, value], and the times run from 0 to 1')
  return keys
}

function text(key, given, stop) {
  const value = given.replace(/^Enum\.\w+\./, ''), here = new URL('/mockup/', location).href
  if (COUNTED.includes(key)) { const number = Number(value); if (value.trim() && Number.isFinite(number)) return number; stop('is a number, or two for a range, such as [1, 2]') }
  if (/\.(new|from[A-Z]\w*)\(/.test(value)) stop('is written in Luau: give the numbers, such as [1, 2], or [[0, 1], [1, 0]] for what changes over time')
  if (/^(data|blob):/.test(value)) stop('is a picture with no file: save it beside scene.js and give its name')
  const file = value.startsWith(here) ? decodeURIComponent(value.slice(here.length).split(/[?#]/)[0]) : value
  return (/\.\w{2,5}$/.test(file) && !/^\w{2,}:/.test(file) ? file.replaceAll('\\', '/') : file).replace(/^(\.\/)+/, '')
}

function value(key, given, stop) {
  if (PICTURES.test(key) && ['string', 'number'].includes(typeof given) && /^\s*[1-9]\d*\s*$/.test(given)) return `rbxassetid://${Number(given)}`
  if (typeof given === 'boolean' || finite(given)) return COLORS.test(key) ? (color(given, stop) ?? stop("is a color: '#ffaa33' or [255, 170, 51]")) : given
  if (typeof given === 'number') stop('is not a number anybody can use')
  if (COLORS.test(key)) {
    const one = color(given, stop)
    if (one) return one
    if (Array.isArray(given) && given.length > 1) {
      const keyed = given.every((each) => Array.isArray(each) && each.length === 2 && finite(each[0]))
      const keys = given.map((each, i) => [keyed ? each[0] : i / (given.length - 1), color(keyed ? each[1] : each, stop)])
      if (keys.every(([, each]) => each)) return sequence(keys, stop)
    }
    stop("is a color: '#ffaa33' or [255, 170, 51], or [[0, '#ffaa33'], [1, '#331100']] for one that changes over time")
  }
  if (typeof given === 'string') { const list = listed(given); return typeof list === 'string' ? text(key, given, stop) : value(key, list, stop) }
  if (given?.isColor) return hex(given)
  if (given?.isVector2 || given?.isVector3) return given.toArray().map(round)
  if (numbers(given)) return given.length <= 3 ? given : stop('is a long row of numbers: what changes over time is a list of [time, value], such as [[0, 1], [1, 0]]')
  if (Array.isArray(given) && given.length && given.every((each) => numbers(each) && (each.length === 2 || each.length === 3))) return sequence(given, stop)
  return stop('is neither a number, true or false, text, nor a list of numbers such as [1, 2]')
}

/** The properties of a piece in the one form everything after this reads: { set, pictures }. A texture is a picture nobody has as a file yet. */
export function properties(name, given) {
  if (!given || Object.getPrototypeOf(given) !== Object.prototype) throw new Error(`${name}: set is an object of properties, such as { Brightness: 3 }`)
  const set = {}, pictures = new Map()
  for (const [key, each] of Object.entries(given)) {
    if (each === undefined) continue
    if (each?.isTexture) pictures.set(key, each)
    else set[key] = value(key, each, (words) => { throw new Error(`${name}: ${key} in set ${words}`) })
  }
  return { set, pictures }
}

/** Where a rebuilt piece is, said by whoever drew it: a picture at 0 s does not show where particles are born, or which way a beam runs. */
export function places(name, as, given) {
  const found = {}, lost = [], stop = (words) => { throw new Error(`${name}: ${words}`) }
  for (const [key, each] of Object.entries(given)) {
    if (each === undefined) continue
    const point = each?.isVector3 ? each.toArray() : each
    if (!numbers(point) || point.length !== 3 || (key === 'size' && point.some((v) => v < 0))) stop(`${key} is [x, y, z] in studs`)
    found[key] = point.map(round)
  }
  const { center, size, from, to, across } = found
  if (as !== 'Beam' && (from || to || across)) stop('from, to and across are for a Beam')
  if (as === 'Beam' && (center || size)) stop('a Beam has from and to, and no center or size')
  if (Boolean(from) !== Boolean(to) || (across && !from)) stop('a Beam needs both ends, from and to')
  if (from) {
    const [start, end, side] = [from, to, across ?? [0, 0, 0]].map((point) => new THREE.Vector3(...point)), along = end.sub(start)
    if (along.length() < 0.001) stop('from and to are the same place')
    if (across && along.normalize().cross(side.normalize()).length() < 0.05) stop('across is the way its width runs, so it cannot run along the beam')
  }
  if (as === 'Beam' && !from) lost.push('has no ends, so nobody can place it: from: [x, y, z] and to: [x, y, z], and across: [x, y, z] for the way its width runs when it does not face the camera. One strip is one Beam')
  if (as === 'ParticleEmitter' && !center) lost.push('never says where its particles are born: center: [x, y, z], and size: [x, y, z] unless they all start at one point')
  const where = center ? { position: center, size: size ?? [0, 0, 0] } : size ? { size } : {}
  return { place: from ? { from, to, across } : where, lost }
}
