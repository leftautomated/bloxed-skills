// Two pictures or two clips, side by side and measured the same way.
import { board } from './render.js'
import { against, motion, still } from './measure.js'
import { post } from './page.js'

const png = (canvas) => canvas.convertToBlob({ type: 'image/png' })

async function picture(url, size) {
  const reply = await fetch(url)
  if (!reply.ok) throw new Error(`${url} is missing`)
  const image = await createImageBitmap(await reply.blob())
  if (!size) return image
  const canvas = new OffscreenCanvas(...size), pen = canvas.getContext('2d', { willReadFrequently: true }), wide = Math.min(image.width, (image.height * size[0]) / size[1])
  pen.fillRect(0, 0, ...size) // what is clear shows black, as it does in the film
  pen.imageSmoothingQuality = 'high'
  pen.drawImage(image, (image.width - wide) / 2, 0, wide, image.height, 0, 0, ...size)
  return canvas
}

/** The first picture's brightness in red and the second's in blue and green: where they are as bright it is gray. */
function overlap(one, two) {
  const canvas = new OffscreenCanvas(one.width, one.height), pen = canvas.getContext('2d'), mix = new ImageData(one.width, one.height)
  const [a, b] = [one, two].map((side) => side.getContext('2d').getImageData(0, 0, one.width, one.height).data)
  const light = (data, i) => 0.2126 * data[i] + 0.7152 * data[i + 1] + 0.0722 * data[i + 2]
  for (let i = 0; i < mix.data.length; i += 4) { const other = light(b, i); mix.data.set([light(a, i), other, other, 255], i) }
  pen.putImageData(mix, 0, 0)
  return canvas
}

function part(canvas, [x, y, w, h], width = 480) {
  const from = [x * canvas.width, y * canvas.height, w * canvas.width, h * canvas.height], out = new OffscreenCanvas(Math.max(8, Math.round(Math.min(width, from[2]))), 1)
  out.height = Math.max(8, Math.round((out.width * from[3]) / from[2]))
  const pen = out.getContext('2d', { willReadFrequently: true })
  pen.imageSmoothingQuality = 'high'
  pen.drawImage(canvas, ...from, 0, 0, out.width, out.height)
  return out
}

const pixels = (canvas) => canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height)
const mean = (all) => Object.fromEntries(Object.keys(all[0]).map((key) => [key, Array.isArray(all[0][key])
  ? all[0][key].map((_, i) => Math.round(all.reduce((sum, one) => sum + one[key][i], 0) / all.length)) : Number((all.reduce((sum, one) => sum + one[key], 0) / all.length).toFixed(2))]))

/** The frames of one side, cut to a region, as brightness from 0 to 1. */
function frames(bytes, [width, height], [x, y, w, h]) {
  const left = Math.floor(x * width), top = Math.floor(y * height), wide = Math.max(4, Math.floor(w * width)), tall = Math.max(4, Math.floor(h * height)), size = width * height
  return Array.from({ length: Math.floor(bytes.length / size) }, (_, n) => {
    const data = new Float32Array(wide * tall)
    for (let v = 0; v < tall; v++) for (let u = 0; u < wide; u++) data[v * wide + u] = bytes[n * size + Math.min(height - 1, top + v) * width + Math.min(width - 1, left + u)] / 255
    return { data, width: wide, height: tall }
  })
}

export default async function compare({ names, times, strip, fps, folder, regions, raw }) {
  const at = (name, i) => `/pictures/${name.toLowerCase()}-${i}.png`
  const firsts = await Promise.all(names.map((name) => picture(at(name, 0))))
  const aspect = Math.min(...firsts.map((image) => image.width / image.height)), width = Math.min(1280, ...firsts.map((image) => Math.round(image.height * aspect))), size = [width, Math.round(width / aspect)]
  const pairs = await Promise.all(times.map((_, i) => Promise.all(names.map((name) => picture(at(name, i), size)))))
  const areas = { 'whole picture': [0, 0, 1, 1], ...regions }, result = { names, times, areas: {} }
  const films = raw && await Promise.all(names.map(async (name) => new Uint8Array(await (await fetch(`/pictures/${name.toLowerCase()}.raw`)).arrayBuffer())))
  for (const [area, box] of Object.entries(areas)) {
    const each = pairs.map((pair) => pair.map((canvas) => still(pixels(part(canvas, box))))), sides = [0, 1].map((k) => mean(each.map((pair) => pair[k])))
    if (films) for (const [k, side] of sides.entries()) {
      side.motion = motion(frames(films[k], raw, box), fps, raw[1])
      await post('say', '') // still at work
    }
    const moments = each.map((pair) => against(...pair, names))
    // An average can hide a moment that is far off, so the worst moment is named.
    result.areas[area] = against(...sides, names).map((row) => {
      const worst = row.off ? -1 : moments.findIndex((rows) => rows.find((one) => one.what === row.what)?.off)
      return worst < 0 ? row : { ...row, ...moments[worst].find((one) => one.what === row.what), says: `at ${times[worst]} s ${moments[worst].find((one) => one.what === row.what).says}` }
    })
  }
  const title = (name) => name[0].toUpperCase() + name.slice(1)
  await post(`save/${folder}/sheet.png`, await png(board(pairs.map((pair, i) => ({ words: `${times[i]} s`, pictures: [...pair, overlap(...pair)] })), [...names.map(title), `Overlap, red is where the ${names[0]} is brighter`], 500)))
  if (strip.length) {
    const steps = await Promise.all(names.map((name) => Promise.all(strip.map((_, i) => picture(at(name, times.length + i), size)))))
    const rows = Object.entries(Object.keys(regions).length ? regions : { 'whole picture': [0, 0, 1, 1] })
      .flatMap(([area, box]) => names.map((name, k) => ({ words: `${title(name)}, ${area}`, pictures: steps[k].map((canvas) => part(canvas, box)) })))
    await post(`save/${folder}/strip.png`, await png(board(rows, strip.map((t) => `${t} s`), 250)))
  }
  return result
}
