// The arithmetic behind the page, kept free of the DOM so Node can test it.

// Every photo was taken in front-facing third person at one fixed spot: the camera sits
// four blocks south of the player at eye height, looking north, with a 70 degree FOV.
const CAMERA = { x: -109.5, y: 71.62, z: 442.5 };
const FOCAL = 540 / Math.tan((35 * Math.PI) / 180);
const EYE = 101.62;
const GATE = { across: 5, up: 2.5 };

export const PHOTO = { width: 1920, height: 1080 };

// World position to photo pixels, or null when it is level with or behind the camera.
export function project([x, y, z]) {
  const depth = CAMERA.z - z;
  if (depth < 1) return null;
  return [960 + ((x - CAMERA.x) / depth) * FOCAL, 540 - ((y - CAMERA.y) / depth) * FOCAL];
}

const mix = (a, b, t) => a + (b - a) * t;

// Recorded once a second. Straight lines between samples are within half a block.
export function pose(route, tick) {
  const at = Math.min(Math.max(tick / 20, 0), route.length - 1);
  const i = Math.min(Math.floor(at), route.length - 2);
  const [a, b] = [route[i], route[i + 1]];
  const turn = ((b[3] - a[3] + 540) % 360) - 180;
  return { x: mix(a[0], b[0], at - i), z: mix(a[2], b[2], at - i), yaw: a[3] + turn * (at - i) };
}

// The four corners of an upright gate the player flies through, in photo pixels.
export function gate(route, tick) {
  const { x, z, yaw } = pose(route, tick);
  const angle = (yaw * Math.PI) / 180;
  const right = [-Math.cos(angle), -Math.sin(angle)];
  const corners = [[-1, 1], [1, 1], [1, -1], [-1, -1]].map(([across, up]) =>
    project([x + right[0] * across * GATE.across, EYE + up * GATE.up, z + right[1] * across * GATE.across]));
  return corners.includes(null) ? null : corners;
}

// Shading cost per million internal pixels, from the experiment log's fit on the base M4.
// Sildur's costs about 1.6 times as much per pixel in the same log.
export const MS_PER_MEGAPIXEL = 1.9;
const PACK_COST = [[/sildur/i, 1.6], [/makeup/i, 1]];

export function estimate(setup, launch, screen) {
  const { resolution, scale } = setup.settings;
  const pixels = ([w, h]) => (w * h * scale * scale) / 1e6;
  const cost = PACK_COST.find(([name]) => name.test(setup.shader))?.[1];
  if (!cost) return null;
  const extra = (pixels(screen) - pixels(resolution)) * MS_PER_MEGAPIXEL * cost;
  const at = fps => Math.min(setup.settings.cap || Infinity, 1000 / Math.max(1000 / fps + extra, 1));
  return { worst: at(launch.worst), fps: at(launch.fps) };
}

// Three launches of one setup moved its average by up to 1.9 FPS, and the log says 1 to 3.
const LAUNCH_NOISE = 3;

export function holds(worst, target) {
  if (Math.abs(worst - target) <= LAUNCH_NOISE) return 'close';
  return worst > target ? 'yes' : 'no';
}

// A damped spring, stepped with the frame's real duration.
export function spring(state, target, seconds, stiffness = 210, damping = 24) {
  let left = Math.min(seconds, 0.1);
  while (left > 0) {
    const dt = Math.min(left, 1 / 120);
    state.v += ((target - state.x) * stiffness - state.v * damping) * dt;
    state.x += state.v * dt;
    left -= dt;
  }
  const resting = Math.abs(target - state.x) < 0.02 && Math.abs(state.v) < 0.05;
  if (resting) Object.assign(state, { x: target, v: 0 });
  return resting;
}
