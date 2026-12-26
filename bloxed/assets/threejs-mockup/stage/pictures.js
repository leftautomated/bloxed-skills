// Pictures, byte for byte: reading what a scene painted, and writing the files that get uploaded. A canvas drops the color under clear pixels, so none is used on the way out.
import * as THREE from 'three'

export const toLinear = Array.from({ length: 256 }, (_, i) => { const v = i / 255; return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4 })
export const toScreen = (v) => (v <= 0.0031308 ? v * 12.92 : 1.055 * v ** (1 / 2.4) - 0.055)
/** A texture's numbers as amounts of light. Three.js reads one with no color space as plain numbers, and TextureLoader leaves it out. */
export const light = (texture) => (texture.colorSpace === THREE.SRGBColorSpace ? (byte) => toLinear[byte] : (byte) => byte / 255)

const DRAWN = [HTMLImageElement, HTMLCanvasElement, HTMLVideoElement, ImageBitmap, OffscreenCanvas]
/** A texture's bytes, in the order its image has them: { data, width, height }. Null when they only exist on the graphics card. */
export function read(texture, width, height) {
  const image = texture.image
  if (!image?.width || !(image.data || DRAWN.some((kind) => image instanceof kind))) return null
  const size = [width ?? image.width, height ?? image.height], canvas = new OffscreenCanvas(...size), pen = canvas.getContext('2d', { willReadFrequently: true })
  if (image.data) {
    if (!(image.data instanceof Uint8Array || image.data instanceof Uint8ClampedArray) || image.data.length !== image.width * image.height * 4) return null
    const own = new ImageData(new Uint8ClampedArray(image.data), image.width, image.height)
    if (size[0] === image.width && size[1] === image.height) return own
    const whole = new OffscreenCanvas(image.width, image.height)
    whole.getContext('2d').putImageData(own, 0, 0)
    pen.drawImage(whole, 0, 0, ...size)
  } else {
    pen.drawImage(image, 0, 0, ...size)
  }
  return pen.getImageData(0, 0, ...size)
}

/** A texture made of these bytes. */
export function made({ data, width, height }, colorSpace) {
  const texture = new THREE.DataTexture(data, width, height)
  return Object.assign(texture, { colorSpace, flipY: true, generateMipmaps: true, magFilter: THREE.LinearFilter, minFilter: THREE.LinearMipmapLinearFilter, needsUpdate: true })
}

/** The same, placed exactly as `like` is. */
export function paint(like, image, colorSpace) {
  const texture = made(image, colorSpace)
  for (const key of ['flipY', 'wrapS', 'wrapT', 'rotation', 'channel', 'anisotropy', 'minFilter', 'magFilter', 'generateMipmaps']) texture[key] = like[key]
  for (const key of ['repeat', 'offset', 'center']) texture[key].copy(like[key])
  return texture
}

/** Carry color a little way into clear pixels, so filtering at an edge does not pull in black. */
export function spread(data, width, height, reach) {
  let edge = []
  const near = [[1, 0], [-1, 0], [0, 1], [0, -1]], done = new Uint8Array(width * height)
  for (let i = 0; i < done.length; i++) if (data[i * 4 + 3]) { done[i] = 1; edge.push(i) }
  for (let pass = 0; pass < reach && edge.length; pass++) {
    const next = []
    for (const i of edge) for (const [dx, dy] of near) {
      const x = (i % width) + dx, y = Math.floor(i / width) + dy, j = y * width + x
      if (x < 0 || y < 0 || x >= width || y >= height || done[j]) continue
      done[j] = 1
      data.copyWithin(j * 4, i * 4, i * 4 + 3)
      next.push(j)
    }
    edge = next
  }
}

const CRC = Uint32Array.from({ length: 256 }, (_, n) => { for (let k = 0; k < 8; k++) n = n & 1 ? 0xedb88320 ^ (n >>> 1) : n >>> 1; return n })
function chunk(kind, body) {
  const all = new Uint8Array(body.length + 12), view = new DataView(all.buffer)
  view.setUint32(0, body.length)
  all.set([...kind].map((letter) => letter.charCodeAt()), 4)
  all.set(body, 8)
  let sum = ~0
  for (let i = 4; i < body.length + 8; i++) sum = CRC[(sum ^ all[i]) & 255] ^ (sum >>> 8)
  view.setUint32(body.length + 8, ~sum)
  return all
}

/** What a picture's bytes come to, so that two that are the same can be told. */
export async function print({ data, width, height }) {
  return [width, height, ...new Uint8Array(await crypto.subtle.digest('SHA-1', data))].join(' ')
}

/** A PNG with exactly these bytes in it, clear pixels included. `gray` keeps one number for each pixel, which is what Roblox asks for in a map of one number. */
export async function png({ data, width, height }, gray = false) {
  let solid = true
  for (let i = 3; i < data.length && solid; i += 4) solid = data[i] === 255
  const size = gray ? 1 : solid ? 3 : 4, long = width * size, all = new Uint8Array((long + 1) * height)
  let row = new Uint8Array(long), last = new Uint8Array(long)
  const tried = Array.from({ length: 5 }, () => new Uint8Array(long))
  for (let y = 0; y < height; y++) {
    if (gray) for (let x = 0; x < width; x++) row[x] = data[(y * width + x) * 4]
    else if (solid) for (let x = 0, i = y * width * 4, o = 0; x < width; x++, i += 4) { row[o++] = data[i]; row[o++] = data[i + 1]; row[o++] = data[i + 2] }
    else row.set(data.subarray(y * long, (y + 1) * long))
    // Each row is written as its difference from the row above or the pixel before, whichever leaves the least to store.
    const sums = [0, 0, 0, 0, 0]
    for (let i = 0; i < long; i++) {
      const left = i >= size ? row[i - size] : 0, up = last[i], corner = i >= size ? last[i - size] : 0, guess = left + up - corner
      const a = Math.abs(guess - left), b = Math.abs(guess - up), c = Math.abs(guess - corner)
      const each = [0, left, up, (left + up) >> 1, a <= b && a <= c ? left : b <= c ? up : corner]
      for (let k = 0; k < 5; k++) { const v = (row[i] - each[k]) & 255; tried[k][i] = v; sums[k] += v < 128 ? v : 256 - v }
    }
    const best = sums.indexOf(Math.min(...sums))
    all[y * (long + 1)] = best
    all.set(tried[best], y * (long + 1) + 1);
    [row, last] = [last, row]
  }
  const head = new Uint8Array(13), view = new DataView(head.buffer)
  view.setUint32(0, width)
  view.setUint32(4, height)
  head.set([8, gray ? 0 : solid ? 2 : 6], 8)
  const packed = new Uint8Array(await new Response(new Blob([all]).stream().pipeThrough(new CompressionStream('deflate'))).arrayBuffer())
  return new Blob([new Uint8Array([137, 80, 78, 71, 13, 10, 26, 10]), chunk('IHDR', head), chunk('IDAT', packed), chunk('IEND', new Uint8Array())], { type: 'image/png' })
}
