// What a file can hold. Roblox takes color, normal, roughness, metalness and an emissive mask. Everything else about a material stays behind.
import * as THREE from 'three'
import { GLTFExporter } from 'three/addons/exporters/GLTFExporter.js'
import * as MikkTSpace from 'three/addons/libs/mikktspace.module.js'
import { computeMikkTSpaceTangents, mergeVertices } from 'three/addons/utils/BufferGeometryUtils.js'
import { light, paint, png, print, read, spread, toLinear, toScreen } from './pictures.js'

const PLASTIC = { roughness: 0.7, metalness: 0 } // how a part with no maps and no chosen material is shown
const KEPT = ['position', 'normal', 'uv', 'color', 'tangent']
export const CROSSES = ['map', 'alphaMap', 'normalMap', 'roughnessMap', 'metalnessMap', 'emissiveMap']
const GRAY = ['roughness', 'metalness', 'emissive'] // maps of one number
const GLOW = 40 // the strongest EmissiveStrength an item on the Marketplace may have
const BLEED = 32 // pixels of color to carry into clear ones, enough for a few sizes of mipmap
export const slug = (name) => name.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '').slice(0, 40) || 'part'
/** Names nobody else has, for files made from names a person gave. */
export function names() {
  const taken = new Set()
  return (name) => { let free = name, i = 2; while (taken.has(free)) free = `${name}_${i++}`; taken.add(free); return free }
}
export const bytes = (color) => { const c = color.clone(); return c.getHex(THREE.SRGBColorSpace).toString(16).padStart(6, '0').match(/../g).map((v) => parseInt(v, 16)) }

/** Whether the scene shows it: it is there, and nothing hides it or anything it is in. */
export function seen(object) {
  for (let up = object; up?.visible; up = up.parent) if (up.isScene) return true
  return false
}

/** Everything in a piece. A piece inside it, such as the flame in a lantern, is its own. */
export function own(object, pieces) {
  const found = []
  const walk = (each) => {
    if (each !== object && pieces.some((piece) => piece.object === each)) return
    found.push(each)
    each.children.forEach(walk)
  }
  walk(object)
  return found
}

/** Where a texture sits on the surface. Two that sit the same way can be read side by side. */
export const placed = ({ channel, flipY, rotation, repeat, offset, center }) => [channel, flipY, rotation, ...repeat, ...offset, ...center].join()

/** Roblox adds the glow to the light and multiplies the sum by the color. Three.js adds the glow whatever the color is. */
function overColor(shader) {
  shader.fragmentShader = shader.fragmentShader.replace('#include <emissivemap_fragment>', '#include <emissivemap_fragment>\n totalEmissiveRadiance *= diffuseColor.rgb;')
}

const biggest = (...textures) => ['width', 'height'].map((side) => Math.max(...textures.filter(Boolean).map((texture) => texture.image?.[side] ?? 1)))

/** One material as Roblox would show it: { material, looks, color, properties, surface, maps, lost, blocked }. `looks` is there when it is drawn in another way than the file has it. What `set` says of the part counts for more than the material. */
function carry(source, set) {
  const chosen = set.Material, lost = [], blocked = [], maps = {}, properties = {}, surface = {}
  const result = { material: source, color: null, properties, surface, maps, lost, blocked }
  if (source.isNodeMaterial) blocked.push('uses a node material: bake it into maps')
  if (source.isShaderMaterial) blocked.push('uses a custom shader: bake it into maps, or declare it as a flipbook')
  else if (source.onBeforeCompile !== THREE.Material.prototype.onBeforeCompile) blocked.push('changes its shader with onBeforeCompile: bake the result into maps')
  const textures = Object.keys(source).filter((key) => source[key]?.isTexture)
  for (const key of textures) if (key !== 'envMap' && !read(source[key], 1, 1)) blocked.push(`has a ${key} that only exists on the graphics card: paint it on a canvas`)
  if (textures.some((key) => CROSSES.includes(key) && source[key].channel > 0)) blocked.push("reads a second set of UVs, and a file keeps the first: geometry.setAttribute('uv', geometry.attributes.uv1), then set the map's channel to 0")
  if (blocked.length) return result

  const out = result.material = new THREE.MeshStandardMaterial({ ...PLASTIC, name: source.name, visible: source.visible, side: source.side, vertexColors: source.vertexColors, flatShading: source.flatShading === true })
  const color = source.map || !set.Color ? (source.color?.clone() ?? new THREE.Color('white')) : new THREE.Color(set.Color), white = color.r > 0.999 && color.g > 0.999 && color.b > 0.999

  // Color and cut out shapes. Only a see through material looks at how clear its maps are.
  const cuts = source.transparent || source.alphaTest > 0, holes = cuts ? source.alphaMap : null
  if (source.map || holes) {
    const like = source.map ?? holes, [width, height] = biggest(source.map, holes)
    const image = source.map ? read(source.map, width, height) : new ImageData(new Uint8ClampedArray(width * height * 4).fill(255), width, height)
    const clear = image.data.some((v, i) => i % 4 === 3 && v < 250)
    if (source.map && white && !holes && source.map.colorSpace === THREE.SRGBColorSpace && !clear) out.map = source.map
    else {
      const alpha = holes && read(holes, width, height), amount = source.map ? light(source.map) : () => 1, tint = [color.r, color.g, color.b]
      for (let i = 0; i < image.data.length; i += 4) {
        for (let c = 0; c < 3; c++) image.data[i + c] = Math.round(toScreen(amount(image.data[i + c]) * tint[c]) * 255)
        image.data[i + 3] = !cuts ? 255 : alpha ? (image.data[i + 3] * alpha.data[i + 1]) / 255 : image.data[i + 3]
      }
      spread(image.data, width, height, BLEED)
      out.map = paint(like, image, THREE.SRGBColorSpace)
    }
    maps.color = out.map
    if (clear && !cuts) lost.push('has clear parts in its color map and is drawn solid, and nobody can say what color those parts are: save the picture without them')
    if (cuts && (holes || clear)) {
      surface.AlphaMode = 'Transparency'
      Object.assign(out, { transparent: source.transparent, alphaTest: source.alphaTest, depthWrite: source.depthWrite })
    }
  } else {
    out.color.copy(color)
    result.color = bytes(color)
  }
  const clearness = Number.isFinite(set.Transparency) ? set.Transparency : source.transparent ? 1 - source.opacity : 0
  if (clearness > 0) {
    properties.Transparency = Number(clearness.toFixed(2))
    Object.assign(out, { transparent: true, opacity: 1 - clearness, depthWrite: source.depthWrite })
  }

  // Bumps.
  if (source.normalMap && source.normalMapType === THREE.ObjectSpaceNormalMap) lost.push('has an object space normal map, and Roblox takes tangent space')
  else if (source.normalMap) {
    const { x, y } = source.normalScale
    if (x === 1 && y === 1) out.normalMap = source.normalMap
    else {
      const image = read(source.normalMap)
      for (let i = 0; i < image.data.length; i += 4) {
        const n = [((image.data[i] / 255) * 2 - 1) * x, ((image.data[i + 1] / 255) * 2 - 1) * y, (image.data[i + 2] / 255) * 2 - 1], long = Math.hypot(...n) || 1
        for (let c = 0; c < 3; c++) image.data[i + c] = Math.round((n[c] / long / 2 + 0.5) * 255)
      }
      out.normalMap = paint(source.normalMap, image, THREE.NoColorSpace)
    }
    maps.normal = out.normalMap
  }

  // Roughness and metalness. A plain number has no file to travel in, and a map of one flat value tends to be refused by moderation.
  const gloss = source.isMeshPhongMaterial && Math.max(source.specular.r, source.specular.g, source.specular.b) > 0.1
  const rough = source.roughness ?? (gloss ? Number(Math.sqrt(2 / (source.shininess + 2)).toFixed(2)) : 1), metal = source.metalness ?? 0
  if (source.roughnessMap || source.metalnessMap) {
    const like = source.roughnessMap ?? source.metalnessMap, [width, height] = biggest(source.roughnessMap, source.metalnessMap)
    const one = source.roughnessMap && read(source.roughnessMap, width, height), two = source.metalnessMap && read(source.metalnessMap, width, height)
    const both = new ImageData(width, height), gray = { roughness: new ImageData(width, height), metalness: new ImageData(width, height) }
    for (let i = 0; i < both.data.length; i += 4) {
      const r = one ? one.data[i + 1] * rough : PLASTIC.roughness * 255, m = two ? two.data[i + 2] * metal : 0
      both.data.set([255, r, m, 255], i)
      gray.roughness.data.set([r, r, r, 255], i)
      gray.metalness.data.set([m, m, m, 255], i)
    }
    out.roughnessMap = out.metalnessMap = paint(like, both, THREE.NoColorSpace)
    out.roughness = out.metalness = 1
    if (one) maps.roughness = paint(like, gray.roughness, THREE.NoColorSpace)
    if (two) maps.metalness = paint(like, gray.metalness, THREE.NoColorSpace)
  }
  if (chosen) {
    if (!source.roughnessMap && !source.metalnessMap) Object.assign(out, { roughness: rough, metalness: metal })
  } else {
    if (metal > 0.05 && !source.metalnessMap) lost.push(`is metal (${metal}) with no metalness map: set: { Material: 'Metal' }, or paint a map that varies`)
    if (rough < 0.45 && !source.roughnessMap && !(metal > 0.05)) lost.push(`is shiny (roughness ${rough}) with no roughness map: set a Material, or paint a map that varies`)
  }

  // Glow.
  const glow = source.emissive && source.emissiveIntensity > 0 && source.emissive.getHex() > 0
  if (glow && source.emissiveMap) {
    const image = read(source.emissiveMap), amount = light(source.emissiveMap), tint = [source.emissive.r, source.emissive.g, source.emissive.b], sum = [0, 0, 0]
    let away = 0, lit = 0
    for (let i = 0; i < image.data.length; i += 4) for (let c = 0; c < 3; c++) sum[c] += amount(image.data[i + c]) * tint[c]
    const top = Math.max(...sum) || 1, hue = sum.map((v) => v / top)
    for (let i = 0; i < image.data.length; i += 4) {
      const each = [0, 1, 2].map((c) => amount(image.data[i + c]) * tint[c]), bright = Math.max(...each)
      if (bright > 0.02) { lit++; if (each.some((v, c) => Math.abs(v / bright - hue[c]) > 0.35)) away++ }
      image.data.fill(Math.round(toScreen(Math.min(1, bright)) * 255), i, i + 3)
      image.data[i + 3] = 255
    }
    if (away > lit * 0.1) lost.push('glows in more than one color, and one tint colors the whole mask')
    // The strength and tint that give the same glow, on average, through the color that is under it.
    const under = out.map && read(out.map, image.width, image.height).data, together = under && placed(out.map) === placed(source.emissiveMap), through = [0, 0, 0]
    let all = 0
    for (let i = 0; i < image.data.length; i += 4) {
      const share = !under || together ? toLinear[image.data[i]] : 1
      all += share
      for (let c = 0; c < 3; c++) through[c] += share * (under ? toLinear[under[i + c]] : [color.r, color.g, color.b][c])
    }
    const needs = hue.map((v, c) => (v * source.emissiveIntensity * all) / Math.max(through[c], 1e-9)), most = Math.min(GLOW, Math.max(...needs)) || 1
    if (needs.some((v, c) => v > GLOW && hue[c] > 0.2)) lost.push('glows where its color is almost black, and Roblox multiplies the glow by the color: paint the color map light there')
    out.emissive.setRGB(...needs.map((v) => Math.min(v, GLOW) / most))
    out.emissiveIntensity = most
    out.emissiveMap = maps.emissive = paint(source.emissiveMap, image, THREE.SRGBColorSpace)
    out.onBeforeCompile = overColor
    Object.assign(surface, { EmissiveTint: bytes(out.emissive), EmissiveStrength: Number(most.toFixed(2)) })
  } else if (chosen === 'Neon') {
    // One plain color, whatever light falls on it.
    const shown = glow && !set.Color ? source.emissive : color, { side, visible, transparent, opacity } = out
    out.color.copy(shown)
    result.color = bytes(shown)
    result.looks = new THREE.MeshBasicMaterial({ color: shown, side, visible, transparent, opacity })
    if (glow && Math.abs(source.emissiveIntensity - 1) > 0.05) lost.push(`glows ${Number(source.emissiveIntensity.toFixed(2))} times as strongly as its color, and Neon has no strength of its own: draw it with emissiveIntensity: 1, or leave Neon out and give it an emissiveMap`)
  } else if (glow) lost.push("glows with no mask: set: { Material: 'Neon' }, or give it an emissiveMap")
  if (chosen === 'Neon' && source.map) lost.push('is Neon with a color map, and Neon is one plain color: leave Neon out and give it an emissiveMap')
  if (source.isMeshBasicMaterial && chosen !== 'Neon') lost.push("is unlit, and Roblox lights everything: set: { Material: 'Neon' }, or give it an emissiveMap")

  // Everything a file leaves behind.
  const stays = {
    bumpMap: 'has a bump map: make it a normal map with stage.normalMap', displacementMap: 'is displaced by a map: move the vertices instead',
    aoMap: 'has an ambient occlusion map: multiply it into the color map', lightMap: 'has a light map: multiply it into the color map', envMap: 'has its own reflections, and Roblox reflects the Sky',
    clearcoat: 'has a clear coat', transmission: "lets light through: set: { Material: 'Glass' } with some Transparency", sheen: 'has a sheen', iridescence: 'has iridescence', anisotropy: 'has stretched highlights',
  }
  if (chosen === 'Glass' && clearness > 0) delete stays.transmission
  for (const [key, words] of Object.entries(stays)) if (source[key]?.isTexture || (typeof source[key] === 'number' && source[key] > 0)) lost.push(words)
  if (source.isMeshToonMaterial || source.isMeshMatcapMaterial) lost.push('has a drawn shading style, and Roblox shades it like everything else')
  if (source.wireframe) lost.push('is a wireframe')
  if (![THREE.NormalBlending, THREE.NoBlending].includes(source.blending)) lost.push('adds its light to what is behind it, or blends in some other way, and a part only covers: bake it to a flipbook, or rebuild it as a Beam')
  if (source.side === THREE.DoubleSide) properties.DoubleSided = true
  if (source.side === THREE.BackSide) lost.push('shows its back faces only: turn the geometry inside out')
  return result
}

/** A note about one mesh of a piece, once. */
export function say(list, piece, mesh, words) {
  const line = mesh === piece.object || !mesh.name ? words : `${mesh.name} ${words}`
  if (!list.includes(line)) list.push(line)
}

/** Give a piece its carried materials, and say what they lose. */
export function convert(piece, pieces) {
  const done = new Map()
  piece.carried = new Map()
  piece.results = new Map()
  for (const child of own(piece.object, pieces)) {
    if (child.isPoints || child.isLine || child.isSprite) piece.blocked.push(`${child.name || child.type} is not a mesh: declare it on its own as rebuilt, or bake it to a flipbook`)
    if (child.isLight) piece.blocked.push(`${child.name || child.type} is a light: declare it on its own as rebuilt`)
    if (!child.isMesh) continue
    if (child.isInstancedMesh || child.isBatchedMesh) { say(piece.blocked, piece, child, `is ${child.isInstancedMesh ? 'an InstancedMesh' : 'a BatchedMesh'}: import one copy and clone it in Roblox, or merge the copies`); continue }
    if (child.isSkinnedMesh) { say(piece.blocked, piece, child, 'is rigged: bring rigs over from the file they were made in'); continue }
    if (child.morphTargetInfluences?.some((v) => v)) say(piece.lost, piece, child, 'changes shape with morph targets, and only its first shape is saved')
    const results = [child.material].flat().map((material) => {
      if (!done.has(material)) done.set(material, carry(material, piece.set))
      const result = done.get(material)
      for (const words of result.lost) say(piece.lost, piece, child, words)
      for (const words of result.blocked) say(piece.blocked, piece, child, words)
      return result
    })
    piece.results.set(child, results)
    const shown = results.map(({ looks, material }) => looks ?? material)
    piece.carried.set(child, Array.isArray(child.material) ? shown : shown[0])
  }
}

/** The corners of a mesh that are drawn with this material, three to a triangle. */
function corners(mesh, material) {
  const { index, attributes, groups, drawRange } = mesh.geometry, first = drawRange.start, last = Math.min(first + drawRange.count, index ? index.count : attributes.position.count), found = []
  const spans = Array.isArray(mesh.material) ? groups.filter((group) => mesh.material[group.materialIndex] === material).map((group) => [group.start, group.start + group.count]) : [[first, last]]
  for (const [from, to] of spans) for (let i = Math.max(from, first); i < Math.min(to, last); i++) found.push(index ? index.getX(i) : i)
  return found
}

/** One material's share of a mesh as it stands in the world, around the mesh's own middle point. Turns, sizes and mirroring are baked in. */
function shape(mesh, material, bumpy, stands) {
  const drawn = corners(mesh, material), places = new Map(), order = drawn.map((i) => { if (!places.has(i)) places.set(i, places.size); return places.get(i) })
  if (!order.length) return null
  let geometry = new THREE.BufferGeometry()
  for (const name of KEPT) {
    const from = mesh.geometry.attributes[name]
    if (!from || (name === 'color' && !material.vertexColors) || (name === 'tangent' && !bumpy)) continue
    const values = new Float32Array(places.size * from.itemSize)
    for (const [i, to] of places) for (let c = 0; c < from.itemSize; c++) values[to * from.itemSize + c] = from.getComponent(i, c)
    geometry.setAttribute(name, new THREE.BufferAttribute(values, from.itemSize))
  }
  const world = stands.clone(), middle = new THREE.Vector3().setFromMatrixPosition(world)
  const mirrored = world.determinant() < 0
  if (mirrored) for (let i = 0; i < order.length; i += 3) [order[i], order[i + 2]] = [order[i + 2], order[i]]
  geometry.setIndex(order)
  geometry.applyMatrix4(world.setPosition(0, 0, 0))
  if (material.flatShading) geometry = geometry.toNonIndexed()
  if (material.flatShading || !geometry.attributes.normal) geometry.computeVertexNormals()
  // Roblox asks for tangents under a normal map, worked out the way the program that made the map did it.
  const { tangent, uv } = geometry.attributes
  if (tangent && mirrored) for (let i = 0; i < tangent.count; i++) tangent.setW(i, -tangent.getW(i))
  if (bumpy && uv && !tangent) geometry = mergeVertices(computeMikkTSpaceTangents(geometry, MikkTSpace))
  return { geometry, middle }
}

/** Pictures as files. The same picture is made once, however many things use it, because Roblox keeps, reviews and loads every upload apart. */
function press() {
  const prints = new Map(), done = new Map()
  const once = async (map, key, make) => { if (!map.has(key)) map.set(key, await make()); return map.get(key) }
  const mark = (texture, how) => once(prints, `${texture.uuid} ${texture.version} ${JSON.stringify(how)}`, () => print(laid(texture, how)))
  return { mark, file: async (texture, how, gray = false) => once(done, `${await mark(texture, how)} ${gray}`, () => png(laid(texture, how), gray)) }
}

/** The model, its maps, and what to set on each part. */
export async function exportModel(stage, save) {
  const root = new THREE.Scene(), files = new Map(), inside = new Map(), unique = names(), { mark, file } = press()
  stage.seek(0)
  for (const piece of stage.pieces.filter((each) => each.fate === 'imports')) {
    // One part for each material of each mesh that is ever seen, because a part in Roblox has one.
    const parts = [...piece.results].filter(([mesh]) => stage.watched.get(mesh)?.seen).map(([mesh, results]) => [mesh, [...new Set(results)].filter((result) => !result.blocked.length && result.material.visible)])
    piece.parts = []
    for (const [i, [mesh, results]] of parts.entries()) {
      const base = parts.length === 1 ? slug(piece.name) : `${slug(piece.name)}_${mesh.name && mesh.name !== piece.name ? slug(mesh.name) : i + 1}`
      const { motion, shown, world } = stage.watched.get(mesh), { Material, ...others } = piece.set, turns = !mesh.geometry.attributes.tangent
      for (const [k, result] of results.entries()) {
        const source = [mesh.material].flat()[piece.results.get(mesh).indexOf(result)], drawn = shape(mesh, source, Boolean(result.material.normalMap), world)
        if (!drawn) continue
        const name = unique(results.length === 1 ? base : `${base}_${k + 1}`), part = new THREE.Mesh(drawn.geometry, await stand(result.material, name, turns, inside, mark))
        part.name = name
        part.position.copy(drawn.middle)
        root.add(part)
        const maps = {}
        for (const [role, texture] of Object.entries(result.maps)) {
          const how = { green: role === 'normal' && turns }, key = `${await mark(texture, how)} ${role}`
          if (!files.has(key)) {
            files.set(key, `textures/${name}_${role}.png`)
            await save(files.get(key), await file(texture, how, GRAY.includes(role)))
          }
          maps[role] = files.get(key)
        }
        piece.moves ||= Boolean(motion)
        piece.parts.push({ name, color: result.color, properties: { ...(Material ? { Material } : {}), ...result.properties, ...others }, surface: result.surface, maps, motion, shown })
      }
    }
    if (!piece.parts.length && !piece.blocked.length) piece.blocked.push('has no mesh in it that is ever visible, so there is nothing to import')
  }
  if (!root.children.length) return
  root.updateMatrixWorld()
  const model = await new GLTFExporter().parseAsync(root, { binary: true, onlyVisible: false }), pictures = new Map()
  for (const { place, texture, how } of inside.values()) pictures.set(place.name, await file(texture, how))
  await save('model.glb', await fill(model, pictures))
}

/** The picture a particle or a beam is drawn with: its color, and how much of it there is. Added light has no opacity of its own, so its brightness goes there, or its dark parts would be a black square. */
function face({ map, alphaMap, blending }, whole) {
  const [width, height] = biggest(map, alphaMap), image = map ? read(map, width, height) : new ImageData(new Uint8ClampedArray(width * height * 4).fill(255), width, height), holes = alphaMap && read(alphaMap, width, height)
  if (!image || (alphaMap && !holes)) return null
  const { data } = image, amount = map ? light(map) : (byte) => byte / 255
  for (let i = 0; i < data.length; i += 4) {
    if (holes) data[i + 3] = (data[i + 3] * holes.data[i + 1]) / 255
    const color = [0, 1, 2].map((c) => amount(data[i + c])), top = blending === THREE.AdditiveBlending ? toScreen(Math.max(...color)) : 1
    for (let c = 0; c < 3; c++) data[i + c] = top && Math.round(toScreen(Math.min(1, color[c] / top)) * 255)
    data[i + 3] *= top
  }
  spread(data, width, height, BLEED)
  return paint(map ?? alphaMap, whole ? image : cell(map ?? alphaMap, image), THREE.SRGBColorSpace)
}

/** The part of a picture that is drawn, such as one leaf out of a sheet of them. */
function cell({ repeat, offset, center, flipY }, image) {
  const sides = [image.width, image.height], [wide, tall] = [0, 1].map((i) => Math.max(1, Math.round(Math.min(1, Math.abs(repeat.getComponent(i))) * sides[i])))
  const [left, low] = [0, 1].map((i) => center.getComponent(i) * (1 - repeat.getComponent(i)) + offset.getComponent(i) + Math.min(0, repeat.getComponent(i))), top = flipY ? 1 - low - tall / image.height : low
  const out = new ImageData(wide, tall), [x0, y0] = [Math.round(left * image.width), Math.round(top * image.height)], round = (v, side) => ((v % side) + side) % side
  for (let y = 0; y < tall; y++) for (let x = 0; x < wide; x++) {
    const from = (round(y0 + y, image.height) * image.width + round(x0 + x, image.width)) * 4
    out.data.set(image.data.subarray(from, from + 4), (y * wide + x) * 4)
  }
  return out
}

/** Pictures that only the scene has: those named in `set`, and the one an effect is drawn with when `set` names none. */
export async function exportPictures(stage, save) {
  const files = new Map(), free = names(), { mark, file } = press()
  stage.seek(0)
  for (const piece of stage.pieces) {
    const { as, set, object } = piece, pictures = new Map(piece.pictures), how = { top: piece.fate !== 'imports' } // a picture for a mesh lies the way its maps do
    if (['ParticleEmitter', 'Beam', 'Trail', 'Decal', 'Texture'].includes(as) && object && !['Texture', 'TextureContent'].some((key) => key in set || pictures.has(key))) {
      const materials = own(object, stage.pieces).flatMap((each) => each.material ?? []), sheet = piece.slides || !['None', undefined].includes(set.FlipbookLayout)
      const looks = new Map(materials.filter((material) => material.map || material.alphaMap).map((material) => [[material.map, material.alphaMap].map((map) => map && [map.uuid, sheet || placed(map)]).join(), material])), [look] = looks.values(), picture = look && face(look, sheet)
      if (looks.size > 1) piece.lost.push(`is drawn with ${looks.size} pictures, and a ${as} has one: name it as Texture in set`)
      if (picture) {
        const { rotation, repeat } = look.map ?? look.alphaMap
        pictures.set('Texture', picture)
        if (rotation || repeat.x < 0 || repeat.y < 0) piece.lost.push('is drawn with its picture turned or mirrored, and the file has it as it was painted: paint it the way it should look')
        if (piece.slides && as === 'ParticleEmitter' && !('FlipbookLayout' in set)) piece.lost.push('shows one part of its picture after another, and the file has all of it: say how it is laid out with FlipbookLayout in set, or declare it as a flipbook')
      } else if (look) piece.lost.push('is drawn with a picture that only exists on the graphics card: save one beside scene.js and name it as Texture in set')
      else if (materials.some((material) => material.isShaderMaterial)) piece.lost.push(`is drawn by a shader, and a ${as} shows a picture: save one beside scene.js and name it as Texture in set`)
      else if (as === 'ParticleEmitter') piece.lost.push('has no Texture, and Roblox then draws its own sparkle: name a picture in set, even if it is a plain white one')
      else if (['Decal', 'Texture'].includes(as)) piece.lost.push(`has no picture, and a ${as} is nothing else: give its material a map, or name one as Texture in set`)
    }
    if (as === 'Decal' && object && !['EmissiveMask', 'EmissiveMaskContent'].some((key) => key in set || pictures.has(key)) && own(object, stage.pieces).flatMap((each) => each.material ?? []).some(({ emissive, emissiveIntensity }) => emissive && emissiveIntensity * Math.max(...emissive) > 0)) {
      piece.lost.push('glows, and only its picture is handed over: say where with EmissiveMaskContent in set, white where it glows, and how with EmissiveStrength and EmissiveTint')
    }
    for (const [key, texture] of pictures) {
      if (!read(texture, 1, 1)) { piece.lost.push(`has a ${key} in set that only exists on the graphics card: paint it on a canvas, or save it beside scene.js`); continue }
      const print = await mark(texture, how)
      if (!files.has(print)) {
        files.set(print, free(`textures/${slug(piece.name)}_${slug(key)}`) + '.png')
        await save(files.get(print), await file(texture, how))
      }
      piece.set[key] = files.get(print)
    }
  }
}

/** The material with a dot in place of each map. The exporter would draw the maps on a canvas, and that drops the color under clear pixels. */
async function stand(material, name, turns, inside, mark) {
  const out = material.clone(), kept = ['wrapS', 'wrapT', 'rotation', 'channel', 'minFilter', 'magFilter', 'colorSpace']
  for (const key of CROSSES) {
    const texture = material[key], how = { green: key === 'normalMap' && turns }
    if (!texture) continue
    const id = [await mark(texture, how), placed(texture), ...kept.map((each) => texture[each])].join()
    if (!inside.has(id)) {
      const place = new THREE.CanvasTexture(new OffscreenCanvas(1, 1))
      for (const each of kept) place[each] = texture[each]
      for (const each of ['repeat', 'offset', 'center']) place[each].copy(texture[each])
      Object.assign(place, { name: `${name}_${key} ${inside.size}`, flipY: false })
      inside.set(id, { place, texture, how })
    }
    out[key] = inside.get(id).place
  }
  return out
}

/** A picture's rows as a file has them. For a mesh the row at v 0 comes first, as in a GLB. One that is looked at by itself has its `top` first. `green` turns green up the picture: Three.js has it along v, unless the mesh came with its own tangents. */
function laid(texture, { top = false, green = false }) {
  const { data, width, height } = read(texture), long = width * 4, out = new Uint8ClampedArray(data.length)
  for (let y = 0; y < height; y++) out.set(data.subarray(y * long, (y + 1) * long), (texture.flipY !== top ? height - 1 - y : y) * long)
  if (green) for (let i = 1; i < out.length; i += 4) out[i] = 255 - out[i]
  return { data: out, width, height }
}

/** Put the real pictures into a GLB, in place of the dots. */
async function fill(model, pictures) {
  const from = new DataView(model), long = from.getUint32(12, true), json = JSON.parse(new TextDecoder().decode(new Uint8Array(model, 20, long))), body = new Uint8Array(model, 28 + long)
  const swap = new Map(), views = []
  for (const { name, source } of json.textures ?? []) swap.set(json.images[source].bufferView, new Uint8Array(await pictures.get(name).arrayBuffer()))
  let at = 0
  for (const [i, view] of json.bufferViews.entries()) {
    const data = swap.get(i) ?? body.subarray(view.byteOffset ?? 0, (view.byteOffset ?? 0) + view.byteLength)
    Object.assign(view, { byteOffset: at, byteLength: data.length })
    views.push([at, data])
    at += Math.ceil(data.length / 4) * 4
  }
  json.buffers[0].byteLength = at
  const words = new TextEncoder().encode(JSON.stringify(json)), room = Math.ceil(words.length / 4) * 4, all = new Uint8Array(28 + room + at), to = new DataView(all.buffer)
  for (const [i, value] of [0x46546c67, 2, all.length, room, 0x4e4f534a].entries()) to.setUint32(i * 4, value, true)
  all.fill(32, 20, 20 + room)
  all.set(words, 20)
  to.setUint32(20 + room, at, true)
  to.setUint32(24 + room, 0x004e4942, true)
  for (const [start, data] of views) all.set(data, 28 + room + start)
  return all
}
