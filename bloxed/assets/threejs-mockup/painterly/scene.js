// A clearing at the sun dial. One stud per unit, +Y up. Change seed in mockup.json for a new scatter.
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js'

const pixelStep = 3 // 1152 x 648 -> 384 x 216. Choose a divisor of both output dimensions.
const pathX = z => -1 - 7 * Math.sin(z * 0.19) + 1.8 * Math.sin(z * 0.38)
const halfWidth = z => 3.4 + 1.35 * Math.cos(z * 0.43)
const { sin, cos, PI } = Math

export default function build({ THREE, stage }) {
  const random = stage.random
  const jitter = range => (2 * random() - 1) * range
  const pick = choices => choices[Math.floor(random() * choices.length)]
  const band = (colors, n) => colors[Math.max(0, Math.min(colors.length - 1, Math.floor(n)))]
  const noise = (x, z, k) => stage.noise(x / 80 + 0.5, z / 80 + 0.5, k)

  // Sample the center of each cell before the stage's output pass. Keep the comparison view clean.
  stage.targetOnly('Stepped silhouettes', new ShaderPass({
    uniforms: { tDiffuse: { value: null }, grid: { value: new THREE.Vector2(...stage.config.size).divideScalar(pixelStep) } },
    vertexShader: 'varying vec2 at; void main(){at=uv; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
    fragmentShader: 'varying vec2 at; uniform sampler2D tDiffuse; uniform vec2 grid; void main(){gl_FragColor=texture2D(tDiffuse,(floor(at*grid)+0.5)/grid);}',
  }), { standIn: 'Use pixelated SurfaceAppearance maps, stepped cuts and a narrow perspective camera. The viewport still draws at device resolution.' })

  stage.sky('Cool fill', { top: '#b0dcff', horizon: '#a2c3eb', ground: '#617491', strength: 0.8 })
  const sun = new THREE.DirectionalLight('#fff1c8', 2.9)
  sun.position.set(-28, 40, 12)
  sun.castShadow = true
  sun.shadow.mapSize.set(2048, 2048)
  Object.assign(sun.shadow.camera, { left: -36, right: 36, top: 36, bottom: -36, far: 100 })
  sun.shadow.normalBias = 0.035
  stage.rebuilt('Afternoon sun', sun, { as: 'Lighting', set: { ClockTime: 15, GlobalShadows: true },
    note: 'Match the cast direction and cool fill in the destination place. The map already carries broad canopy shade.' })

  // Paint large pools first, then break only their edges. Use the same world coordinates for leaves and soil.
  const grass = ['#10354a', '#144b52', '#176557', '#218054', '#39964b', '#68af48', '#9bc94e', '#c5d957']
  const earth = ['#40455b', '#5a5961', '#82705e', '#ab865b', '#cf995c', '#e3b269', '#f4cd80', '#ffde94']
  function light(x, z) {
    const clearing = Math.max(0, 1 - Math.hypot(x / 26, z / 21))
    return 1 + 3.7 * clearing + 6 * (noise(x + z * 0.5, z * 1.35, 8) - 0.5)
      + 2 * (noise(x, z, 21) - 0.5) + 1.6 * (noise(x, z, 52) - 0.5)
  }
  const edge = (x, z) => Math.abs(x - pathX(z)) - halfWidth(z) + 1.6 * (noise(x, z, 29) - 0.5)
  const rgb = hex => hex.slice(1).match(/../g).map(s => parseInt(s, 16) / 255)
  const lawn = grass.map(rgb), dirt = earth.map(rgb)
  const map = stage.texture(512, (u, v) => {
    const x = (u - 0.5) * 80, z = (0.5 - v) * 80
    const grit = noise(x, z * 1.6, 137) - 0.5
    const trail = edge(x, z) + grit * 1.6 < 0
    const dab = noise(x, 1.6 * z, 66) - 0.5
    // Shade behind the arc keeps the edge legible without a flash.
    const shade = 2.9 * Math.max(0, 1 - Math.hypot((x - 1.7) / 6, (z + 0.9) / 6))
    return band(trail ? dirt : lawn, light(x, z) - shade + (trail ? 0.6 + 3 * dab : 1.5 * dab) + grit * 1.45)
  })
  Object.assign(map, { magFilter: THREE.NearestFilter, minFilter: THREE.NearestMipmapNearestFilter, anisotropy: 1 })
  const ground = new THREE.Mesh(new THREE.BoxGeometry(80, 1, 80), new THREE.MeshStandardMaterial({ map, roughness: 0.7 }))
  // Side walls use only a one stud strip of the map.
  const wall = ground.geometry.attributes
  for (let i = 0; i < wall.uv.count; i++) if (!wall.normal.getY(i)) wall.uv.setY(i, wall.uv.getY(i) / 80)
  ground.position.y = -0.5
  stage.imports('Painted trail', ground, { set: { CastShadow: false }, note: 'Set SurfaceAppearance.ResampleMode to Pixelated in Studio. Keep walking collision on the greybox.' })

  // Batch closed shapes by pivot. Each face samples a swatch on one shared color map.
  const swatches = [], clay = new THREE.MeshStandardMaterial({ roughness: 0.7, flatShading: true })
  const box = new THREE.BoxGeometry().toNonIndexed(), stone = new THREE.DodecahedronGeometry(1)
  const leaf = new THREE.IcosahedronGeometry(1), trunk = new THREE.CylinderGeometry(0.72, 1, 1, 7).toNonIndexed()
  // A tapered four-face blade with its origin at the root.
  const vertices = [[0.42, 1, 0], [-0.5, 0, -0.25], [0, 0, 0.5], [0.5, 0, -0.25]]
  const blade = new THREE.BufferGeometry()
  const faces = [0, 1, 2, 0, 2, 3, 0, 3, 1, 1, 3, 2]
  blade.setAttribute('position', new THREE.Float32BufferAttribute(faces.flatMap(i => vertices[i]), 3))
  function batch(name, pivot = [0, 0, 0], shadow = true) {
    const positions = [], uv = [], point = new THREE.Vector3(), rotation = new THREE.Euler()
    const origin = new THREE.Vector3(), along = new THREE.Vector3(), across = new THREE.Vector3()
    const mesh = new THREE.Mesh(new THREE.BufferGeometry(), clay)
    mesh.position.set(...pivot)
    stage.imports(name, mesh, { set: { CastShadow: shadow } })
    const add = (shape, color, x, y, z, w, h, d, yaw = 0, tilt = 0) => {
      let index = swatches.indexOf(color)
      if (index < 0) index = swatches.push(color) - 1
      if (index >= 256) throw new Error('The palette needs a larger atlas')
      rotation.set(0, yaw, tilt, 'YXZ')
      const a = shape.attributes.position
      for (let i = 0; i < a.count; i++) {
        point.fromBufferAttribute(a, i)
        point.set(point.x * w, point.y * h, point.z * d).applyEuler(rotation)
        positions.push(x + point.x, y + point.y, z + point.z)
        // Lay each triangle flat within its swatch, preserving aspect even on long blades.
        if (i % 3 === 0) origin.copy(point)
        if (i % 3 === 1) along.subVectors(point, origin)
        if (i % 3 === 2) {
          across.subVectors(point, origin)
          const length = along.length(), scale = 0.4 / (16 * Math.max(length, across.length()))
          const u = (index % 16 + 0.5) / 16, v = (Math.floor(index / 16) + 0.5) / 16
          const projection = across.dot(along.normalize())
          uv.push(u, v, u + length * scale, v, u + projection * scale, v + across.cross(along).length() * scale)
        }
      }
    }
    const finish = () => {
      mesh.geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3))
      mesh.geometry.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2))
      mesh.geometry.computeVertexNormals()
      return mesh
    }
    return { add, finish }
  }

  // A dark frame of boles, roots and overlapping crowns. Leave the bend open.
  const woods = batch('Coppice')
  const trees = [[-23,-12], [-18,-16], [-13,-20], [-8,-23], [7,-24], [14,-18], [20,-16], [24,-9],
    [-25,0], [-24,11], [25,6], [-21,23], [21,24], [12,29], [-14,30]]
  for (const [x, z] of trees) {
    const r = 1.25 + random()
    woods.add(trunk, '#503842', x, 6, z, r, 12.4, r, random())
    woods.add(trunk, '#453542', x, 1.2, z, r * 1.35, 2.6, r * 1.35)
    for (let j = 0; j < 6; j++) {
      const a = j * PI / 3
      woods.add(leaf, '#543d42', x + r * cos(a), 0.2, z - r * sin(a), r * 1.4, 0.65, 0.62, a, -0.23)
    }
    for (let j = 0; j < 24; j++) {
      const a = j * 2.4, reach = Math.sqrt(j) * 1.05
      const y = 14 - reach * 0.76 + jitter(1.2)
      const green = band(grass, (y - 9) * 0.85 + jitter(1) + (z > 0 ? -1 : 1))
      const cx = x + reach * cos(a), cz = z + reach * sin(a)
      woods.add(leaf, green, cx, y, cz, 2.8, 2, 2.6, random(), jitter(0.4))
      if (j % 2 === 0) woods.add(leaf, band(grass, grass.indexOf(green) + 1), cx - 1.1, y + 1.45, cz + 0.64, 1.12, 0.65, 1.14, a)
    }
  }
  woods.finish()
  const shrubs = batch('Bramble banks')
  for (let i = 0; i < 74; i++) {
    const x = jitter(27), z = jitter(24)
    if (edge(x, z) < 3 || Math.hypot(x, z) < 11 || Math.hypot(x - 8, z + 3) < 5) continue
    const r = 0.75 + random() * 1.7
    shrubs.add(stone, '#253e49', x, 0.45, z, r, r * 0.77, r * 0.86, random())
    for (let j = 0; j < 10; j++) {
      const dx = jitter(r * 0.8), dz = jitter(r * 0.7)
      const k = light(x, z) + jitter(1.5) - dx
      shrubs.add(leaf, band(grass, k), x + dx, r * 0.78 + jitter(0.35), z + dz, r * 0.51, r * 0.49, r * 0.57, random(), jitter(0.5))
    }
  }
  shrubs.finish()

  // Closed wedges in tufts. Only the close tufts get individual pivots for wind.
  function tuft(bank, x, z, value, size) {
    const lean = jitter(0.45)
    for (let i = 0; i < 5; i++) {
      bank.add(blade, band(grass, value + jitter(1.4)), x + jitter(0.5), -0.04, z + jitter(0.38),
        0.22 + random() * 0.24, size * (0.55 + random() * 0.65), 0.25, jitter(0.6), lean + jitter(0.36))
    }
  }
  for (let strip = 0; strip < 4; strip++) {
    const flecks = batch('Wildflowers and gravel ' + strip, [0, 0, 0], false)
    const bank = batch('Grass ' + strip, [0, 0, 0], false)
    for (let i = 0; i < 630; i++) {
      const x = jitter(28), z = -26 + (strip + random()) * 13
      const k = light(x, z)
      if (edge(x, z) < -0.3) {
        if (random() < 0.33) flecks.add(leaf, band(earth, k + jitter(2.5)), x, 0, z, 0.1 + random() * 0.35, 0.12, 0.2, random())
        continue
      }
      if (noise(x, z, 16) < 0.28) continue
      tuft(bank, x, z, k + 1.9, 0.48 + random() * 0.68)
      if (random() < 0.15) {
        const tint = pick(['#ffca35', '#ffed88', '#ffecc7', '#8ebaff', '#ff8557'])
        for (let j = 0; j < 5; j++) flecks.add(box, tint, x + jitter(0.82), 0.65 + jitter(0.29), z + jitter(0.65), 0.22, 0.19, 0.18, random())
      }
    }
    bank.finish()
    flecks.finish()
  }
  const wind = []
  for (const z of [-11, -8, -4, 0, 3, 6, 9, 12]) for (const side of [-1, 1]) {
    const x = pathX(z) + side * (halfWidth(z) + 1)
    const patch = batch('Sedge ' + wind.length, [x, 0, z], false)
    for (let i = 0; i < 4; i++) tuft(patch, jitter(0.36), jitter(0.32), light(x, z) + 2.4, 1.25)
    wind.push(patch.finish())
  }

  // A split lintel of moss and a brass sun inlaid on the front of the waystone.
  const marker = batch('Sun marker', [8, 0, -3])
  const slate = '#708392', brass = '#ffce59', ink = '#25233b', cream = '#fff2c0'
  marker.add(stone, '#46536a', 0, 0.38, 0, 2.6, 1, 1.85)
  marker.add(trunk, slate, 0, 2.6, 0, 1.9, 4.4, 1.27, 0.44)
  marker.add(box, '#53596e', 0, 4.8, 0, 3.52, 0.66, 2.55, 0, -0.07)
  marker.add(box, '#304059', 0, 3.12, 1.05, 1.52, 1.52, 0.35, 0, PI / 4)
  marker.add(box, brass, 0, 3.12, 1.25, 1.05, 1.05, 0.12, 0, PI / 4)
  marker.add(box, ink, 0, 3.12, 1.35, 0.52, 0.52, 0.12, 0, PI / 4)
  for (let i = 0; i < 26; i++) {
    const x = jitter(1.55), z = jitter(1.14)
    marker.add(leaf, band(grass, 5 - x + jitter(1.2)), x, 5.15 - x * 0.07, z, 0.78, 0.24 + random() * 0.4, 0.6, random())
  }
  for (const x of [-1.6, -1.2, 1.44]) marker.add(blade, grass[4], x, 5.28 - x * 0.07, 1.32, 0.55, 1.27, 0.35, 0, PI)
  marker.finish()

  // The traveler faces right. Boots stay planted as the shoulders coil.
  const boots = batch('Boots', [-2, 0, 2])
  for (const side of [-1, 1]) {
    boots.add(box, ink, side * 0.53, 0.84, 0, 0.64, 1.45, 0.76, -0.3, side * 0.16)
    boots.add(box, '#673442', side * 0.64 + 0.1, 0.35, 0.12, 0.78, 0.63, 1.05, 0.5)
  }
  boots.finish()
  const coat = batch('Wayfarer', [-2, 1.22, 2])
  coat.add(trunk, '#22345d', 0, 0.85, 0, 1.12, 1.95, 0.86)
  coat.add(trunk, brass, 0, 0.22, 0, 1.16, 0.22, 0.92)
  coat.add(box, '#394877', -0.8, 1, 0.18, 0.72, 1.2, 0.82, 0, -0.35)
  coat.add(leaf, '#703e34', -0.99, 0.45, 0.48, 0.43, 0.42, 0.43)
  coat.add(stone, '#e5af65', 0, 2.89, 0, 1.21, 1.18, 1.15)
  coat.add(stone, ink, 0.48, 2.79, 0.6, 0.93, 0.85, 0.76, 0.45)
  for (const x of [0.34, 0.92]) coat.add(box, cream, x, 2.9, 1.34 - x * 0.21, 0.17, 0.39, 0.23)
  coat.add(stone, cream, -0.05, 3.47, 0, 1.28, 0.81, 1.2)
  coat.add(leaf, brass, -0.71, 4.05, 0, 0.26, 0.76, 0.22, 0, 0.73)
  coat.add(trunk, '#ff4616', 0, 2.03, 0.16, 1.35, 0.67, 1.36)
  const body = coat.finish()
  const silk = batch('Persimmon scarf', [-2.8, 3.29, 2])
  silk.add(box, '#ff4719', -0.85, 0.26, 0, 2.05, 0.62, 0.46, 0, -0.3)
  silk.add(box, '#ff6020', -2.46, 0.36, 0, 1.6, 0.57, 0.45, 0, 0.24)
  silk.add(box, '#d82e21', -1.86, -0.25, 0, 1.64, 0.35, 0.32, 0, 0.32)
  const scarf = silk.finish()
  const hand = [-0.83, 2.75, 2.8]
  const sleeve = batch('Sword arm', [-1.26, 2.62, 2.48])
  sleeve.add(box, '#334978', 0, 0, 0, 1.23, 0.66, 0.71, -0.44)
  sleeve.add(leaf, '#703e34', 0.51, 0.08, 0.31, 0.47, 0.46, 0.47)
  sleeve.finish()
  const sword = batch('Daybreak', hand)
  sword.add(box, ink, 0.44, 0, 0, 1.46, 0.38, 0.38)
  sword.add(box, brass, 1, 0, 0, 0.24, 1.21, 0.48)
  sword.add(box, '#b7eafa', 2.53, 0, 0, 3.06, 0.46, 0.28)
  sword.add(box, '#fcffff', 2.55, 0.17, 0.04, 2.98, 0.17, 0.29)
  sword.add(box, '#e0fbff', 4.02, 0, 0, 0.34, 0.34, 0.25, 0, PI / 4)
  const weapon = sword.finish()

  // A tapered solid crescent and a finite burst. No transparent layers or screen flash.
  const outline = new THREE.Shape()
  outline.absarc(0, 0, 4.58, 0, 1.94, false)
  outline.quadraticCurveTo(3.89, 4.19, 4.12, 0)
  outline.closePath()
  const arc = new THREE.Mesh(new THREE.ExtrudeGeometry(outline, { depth: 0.18, bevelEnabled: false, curveSegments: 9 }),
    new THREE.MeshBasicMaterial({ color: '#fffbd3' }))
  arc.geometry.deleteAttribute('uv') // solid Neon has no map
  arc.position.set(...hand)
  stage.imports('Sweep', arc, { set: { Material: 'Neon', CastShadow: false }, note: 'Cosmetic timing study. Rebuild from weapon attachments or show this mesh briefly during the swing.' })
  const sparks = stage.imports('Sparks', new THREE.Group(), { set: { Material: 'Neon', CastShadow: false } })
  for (let i = 0; i < 9; i++) {
    const s = i % 3 === 0 ? 0.47 : 0.3
    sparks.add(new THREE.Mesh(new THREE.BoxGeometry(s, s, s), new THREE.MeshBasicMaterial({ color: i % 2 ? '#ff751b' : '#bcffff' })))
  }

  const colors = swatches.map(rgb)
  clay.map = stage.texture(256, (u, v) => colors[Math.floor(u * 16) + 16 * Math.floor(v * 16)] ?? [0, 0, 0])
  const smooth = (t, a, b) => THREE.MathUtils.smoothstep(t, a, b)
  return ({ t }) => {
    const phase = t * 2 * PI / 3
    for (const tuft of wind) tuft.rotation.z = 0.21 * sin(phase * 2 - tuft.position.x * 0.46 + tuft.position.z * 0.29)
    const load = smooth(t, 0.92, 1.25), cut = smooth(t, 1.25, 1.54), rest = smooth(t, 1.64, 2.12)
    body.rotation.z = 0.19 * load - 0.34 * cut + 0.15 * rest
    scarf.rotation.z = 0.12 * sin(phase * 2) - 0.24 * (cut - rest)
    weapon.rotation.z = 0.48 + 0.86 * load - 1.75 * cut + 0.89 * rest
    arc.visible = t >= 1.415 && t < 1.63
    arc.rotation.z = weapon.rotation.z
    sparks.children.forEach((spark, i) => {
      const end = 0.22 + 0.02 * i, age = THREE.MathUtils.clamp(t - 1.44, 0, end)
      const a = i * 2.4, r = 0.72 + age * (8 + i)
      spark.visible = age > 0 && age < end
      spark.position.set(3.4 + cos(a) * r, 2.3 + sin(a) * r * 0.66 + 5 * age - 9 * age * age, 3 + 0.2 * i)
      spark.rotation.z = a + age * 5
    })
  }
}
