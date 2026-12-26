// A rune stone, to show how a mockup is put together. Replace it with your own asset.
// One unit is one stud, y is up. Everything visible is declared through stage, so the tool knows what crosses into Roblox and what does not.
// The function returned at the end places everything for a moment t. Work only from t and stage.random(): the same t has to draw the same picture.

export default function build({ THREE, scene, stage }) {
  // Light. Roblox makes its own, so these are declared as what they get rebuilt as.
  stage.sky('sky', { top: '#33415f', horizon: '#6f7f9c', ground: '#1d1c22', strength: 0.55 })
  const moon = new THREE.DirectionalLight('#b9ccff', 1.6)
  moon.position.set(-7, 12, 8)
  moon.castShadow = true
  moon.shadow.mapSize.set(2048, 2048)
  Object.assign(moon.shadow.camera, { left: -12, right: 12, top: 12, bottom: -12, far: 40 })
  moon.shadow.bias = -0.0005
  stage.rebuilt('moonlight', moon, { as: 'Lighting', set: { ClockTime: 0 } })

  // Imports: closed meshes, with their look in maps. Whatever is only a number on the material does not cross.
  const rough = (u, v) => 0.55 * stage.noise(u, v, 6) + 0.3 * stage.noise(u, v, 17) + 0.15 * stage.noise(u, v, 43)
  const rune = (u, v) => { // a ring with a line through it, measured in studs on the front face
    const x = (u - 0.5) * 3.2, y = (v - 0.58) * 6.4, ring = Math.abs(Math.hypot(x, y) - 0.85) - 0.05, line = Math.max(Math.abs(x) - 0.05, Math.abs(y) - 1.5)
    return 1 - THREE.MathUtils.smoothstep(Math.min(ring, line), 0, 0.05)
  }
  const stone = new THREE.MeshStandardMaterial({
    // Light where the rune is: Roblox multiplies a glow by the color under it, and nothing glows on black.
    map: stage.texture(512, (u, v) => { const k = 0.3 + 0.32 * rough(u, v) + 0.25 * rune(u, v); return [k, k * 0.99, k * 1.04] }),
    normalMap: stage.normalMap(512, (u, v) => rough(u, v) - 0.7 * rune(u, v), 0.02),
    roughnessMap: stage.texture(256, (u, v) => { const k = 0.95 - 0.25 * rough(u, v); return [k, k, k] }, { data: true }),
    emissive: '#38e0c8', emissiveIntensity: 1.1,
    emissiveMap: stage.texture(512, (u, v) => { const k = rune(u, v); return [k, k, k] }),
  })
  const slab = new THREE.Mesh(worn(new THREE.BoxGeometry(3.2, 6.4, 1.1, 12, 24, 4)), stone)
  slab.position.y = 3.2
  stage.imports('stone', slab)

  // A flipbook: a live effect, baked into frames for a ParticleEmitter. size is the area it needs, with room to spare.
  const wisp = new THREE.Mesh(new THREE.PlaneGeometry(5, 5), new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, uniforms: { t: { value: 0 } },
    vertexShader: 'varying vec2 p; void main() { p = uv * 2.0 - 1.0; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
    fragmentShader: `varying vec2 p; uniform float t;
      void main() { float r = length(p), a = atan(p.y, p.x);
        float arms = 0.5 + 0.5 * sin(a * 3.0 + r * 9.0 - t * 2.0944), ring = smoothstep(0.95, 0.6, r) * smoothstep(0.3, 0.62, r);
        gl_FragColor = vec4(mix(vec3(0.02, 0.3, 0.34), vec3(0.25, 0.95, 0.8), arms) * 0.4, arms * arms * ring); }`,
  }))
  wisp.position.set(0, 3.7, 0.95)
  stage.flipbook('wisp', wisp, { size: [5, 5], center: [0, 3.7, 0.95], seconds: 3, blend: 'add' })

  // Rebuilt: Roblox has a class for it. set is a first guess, tuned in Studio against the approved pictures.
  const glow = new THREE.PointLight('#38e0c8', 16, 14)
  glow.position.set(0, 3.7, 2)
  stage.rebuilt('rune glow', glow, { as: 'PointLight', set: { Brightness: 2, Range: 14 } })
  const dot = stage.texture(32, (u, v) => { const k = 1 - THREE.MathUtils.smoothstep(Math.hypot(u - 0.5, v - 0.5), 0.1, 0.5); return [k, k, k] })
  // The size of points depends on the camera: 0.2 covers 0.14 studs through one of 70 degrees, which is what Size is in Roblox.
  const motes = new THREE.Points(new THREE.BufferGeometry(), new THREE.PointsMaterial({ map: dot, color: '#8ff5e4', size: 0.2, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false }))
  const starts = Array.from({ length: 36 }, () => [stage.random() * 6 - 3, stage.random() * 6, stage.random() * 3 - 0.5, stage.random()])
  motes.geometry.setAttribute('position', new THREE.Float32BufferAttribute(new Float32Array(starts.length * 3), 3))
  motes.frustumCulled = false
  stage.rebuilt('motes', motes, { as: 'ParticleEmitter', center: [0, 3, 1], size: [6, 6, 3], set: { Rate: 9, Lifetime: [3, 5], Speed: [0.5, 1], Size: 0.14, LightEmission: 1 } })
  stage.bloom('glow', { strength: 0.3, radius: 0.5, threshold: 0.6 }, { set: { Intensity: 0.4, Size: 24, Threshold: 1 } })

  // Target only: Roblox has nothing that does this, so say what a player sees instead.
  scene.fog = new THREE.FogExp2('#1b1e24', 0.018)
  stage.targetOnly('mist', scene.fog, { standIn: 'Atmosphere with a little Density, which thins out nearby things less' })

  // Context: there to judge the piece against, and not handed over.
  const ground = new THREE.Mesh(new THREE.CircleGeometry(24, 48), new THREE.MeshStandardMaterial({ color: '#23262b', roughness: 0.95 }))
  ground.rotation.x = -Math.PI / 2
  stage.context('ground', ground)
  stage.figure([4.6, 0, 1.2])

  return ({ t }) => {
    wisp.material.uniforms.t.value = t
    glow.intensity = 16 * (1 + 0.12 * Math.sin(t * 5.1) + 0.06 * Math.sin(t * 11.7))
    const at = motes.geometry.attributes.position
    starts.forEach(([x, y, z, k], i) => at.setXYZ(i, x + 0.3 * Math.sin(t * 1.3 + k * 20), (y + t * (0.5 + 0.5 * k)) % 6, z))
    at.needsUpdate = true
  }

  // Wider at the foot and a little worn, and still one closed mesh.
  function worn(geometry) {
    const at = geometry.attributes.position, { normal, uv } = geometry.attributes, seen = new Map()
    for (let i = 0; i < at.count; i++) {
      const [x, y, z] = [at.getX(i), at.getY(i), at.getZ(i)], key = [x, y, z].map((v) => v.toFixed(3)).join()
      if (!seen.has(key)) seen.set(key, [0, 0, 0].map(() => (stage.random() - 0.5) * 0.07)) // corners in one place move together, so no seam opens
      const [a, b, c] = seen.get(key), wide = 1 - 0.2 * ((y + 3.2) / 6.4) ** 2
      if (normal.getZ(i) < 0.5) uv.setX(i, 0.02 + 0.18 * uv.getX(i)) // only the front shows the rune: the other faces use the plain edge of the map
      at.setXYZ(i, x * wide + a, y > 3.1 ? y - 0.35 * Math.abs(x) + b : y, z * wide + c)
    }
    geometry.computeVertexNormals()
    return geometry
  }
}
