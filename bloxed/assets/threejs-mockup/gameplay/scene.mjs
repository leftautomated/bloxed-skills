// A recorded camera pass. Each particle is a camera-facing quad in camera space, positive depth forward.
function number(n, low, high = Infinity) {
  if (!Number.isFinite(n) || n < low || n > high) throw Error('Missing or invalid measurement ' + n);
  return n;
}

export function coverage({aspect, fov, quads}) {
  number(aspect, 0.01, 100);
  const span = 2 * Math.tan(number(fov, 1, 179) * Math.PI / 360);
  const clip = n => Math.min(1, Math.max(0, n + 0.5));
  const extent = (center, size, scale) => clip((center + size / 2) / scale) - clip((center - size / 2) / scale);
  if (!Array.isArray(quads)) throw Error('Expected a list of particle quads.');
  let layers = 0;
  for (const [x, y, depth, width, height] of quads) {
    for (const n of [x, y, depth]) number(n, -Infinity);
    number(width, 0); number(height, 0);
    if (depth > 0) layers += extent(x, width, span * depth * aspect) * extent(y, height, span * depth);
  }
  return layers;
}

export function inspect({budget, frames}) {
  number(budget, 0);
  if (!Array.isArray(frames) || !frames.length) throw Error('No camera samples.');
  const findings = [], totals = {changes: 0, reloads: 0, peak: 0, peakAt: null};
  let previous = -1;
  for (const f of frames) {
    if (number(f.ms, 0) <= previous) throw Error('Camera samples must increase in time.');
    previous = f.ms;
    const layers = coverage(f);
    if (layers > totals.peak) Object.assign(totals, {peak: layers, peakAt: f.ms});
  }
  if (totals.peak > budget) findings.push({issue: 'overdraw', ms: totals.peakAt});
  if (frames.some(f => 'landmark' in f)) {
    if (frames.length < 5) throw Error('Record an approach, a reversal and a return.');
    let last, lastDelta, reversals = 0, loadedOnce = false;
    for (const [i, f] of frames.entries()) {
      const m = f.landmark;
      if (!m || typeof m.lod !== 'string' || !m.lod || !['loaded', 'visible', 'required'].every(k => typeof m[k] === 'boolean'))
        throw Error('Incomplete landmark observation.');
      number(m.distance, 0); number(m.area, 0, 1); number(m.luma, 0, 1);
      const flag = issue => findings.push({issue, ms: f.ms, frame: i});
      if (m.required && (!m.visible || !m.loaded || !m.area)) flag('missing landmark');
      if (last) {
        const delta = m.distance - last.distance;
        if (delta && lastDelta && Math.sign(delta) !== Math.sign(lastDelta)) reversals++;
        if (delta) lastDelta = delta;
        if (m.loaded && !last.loaded && loadedOnce) totals.reloads++;
        if (m.loaded && last.loaded && m.lod !== last.lod) totals.changes++;
        // Compare apparent area corrected for distance and zoom, over a short head-on pass.
        const corrected = (p, frame) => p.area * (p.distance * Math.tan(frame.fov * Math.PI / 360)) ** 2 * frame.aspect;
        if (last.visible && m.visible && m.loaded && last.loaded) {
          const a = corrected(last, frames[i - 1]), b = corrected(m, f);
          if (Math.abs(a - b) > 0.3 * Math.max(a, b)) flag('silhouette pop');
        }
        if (i >= 2 && m.visible && last.visible && frames[i - 2].landmark.visible &&
            Math.abs(m.luma - last.luma) > 0.25 && Math.abs(m.luma - frames[i - 2].landmark.luma) < 0.05)
          flag('surface flicker');
      }
      loadedOnce ||= m.loaded;
      last = m;
    }
    if (reversals < 2) throw Error('Cross the boundary in both directions at least twice.');
    if (totals.changes > 2) findings.push({issue: 'detail churn'});
    if (totals.reloads > 1) findings.push({issue: 'streaming churn'});
  }
  return {scope: frames[0].landmark ? 'camera and landmark' : 'camera only', ...totals, findings};
}
