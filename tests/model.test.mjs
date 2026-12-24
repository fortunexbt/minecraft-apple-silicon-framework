import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { estimate, gate, holds, pose, project, spring } from '../site/model.js';

const read = path => JSON.parse(readFileSync(new URL(path, import.meta.url)));
const route = read('../silicon_shader/workloads/overworld-v1.json').route.samples
  .map(s => [...s.position, s.yaw ?? 180]);

test('the camera model puts the player where the photo shows them', () => {
  // In the 1920 by 1080 captures the eyes sit on the centre line and the feet near y 855.
  const [x, eyes] = project([-109.5, 71.62, 438.5]);
  assert.equal(Math.round(x), 960);
  assert.equal(Math.round(eyes), 540);
  const [, feet] = project([-109.5, 70, 438.5]);
  assert.ok(feet > 840 && feet < 870, `feet at ${feet}`);
});

test('nothing behind the camera is drawn', () => {
  assert.equal(project([-109.5, 71, 443]), null);
  const behind = route.map(([x, y, z, yaw]) => [x, y, z + 40, yaw]);
  assert.equal(gate(behind, 0), null);
});

test('the route flies north, turns through the fourth stretch and leaves west', () => {
  assert.equal(pose(route, 100).yaw, 180);
  assert.equal(pose(route, 179).yaw, 180);
  assert.equal(pose(route, 241).yaw, 90);
  assert.equal(pose(route, 400).yaw, 90);
  const middle = pose(route, 210).yaw;
  assert.ok(middle > 90 && middle < 180);
});

test('gates recede along the route', () => {
  const height = tick => { const [a, , , d] = gate(route, tick); return d[1] - a[1]; };
  assert.ok(height(100) > height(140) && height(140) > height(180));
});

const setup = { shader: "Sildur's Vibrant Lite", settings: { resolution: [3024, 1898], scale: 0.5, cap: 120 } };
test('the estimate returns the measurement on the measured screen', () => {
  const same = estimate(setup, { worst: 90, fps: 100 }, [3024, 1898]);
  assert.ok(Math.abs(same.worst - 90) < 1e-9 && Math.abs(same.fps - 100) < 1e-9);
});
test('the estimate uses the logged cost per pixel and respects the cap', () => {
  const big = estimate(setup, { worst: 90, fps: 100 }, [5120, 2880]);
  const extra = (5120 * 2880 - 3024 * 1898) * 0.25 / 1e6 * 1.9 * 1.6;
  assert.ok(Math.abs(1000 / big.fps - (10 + extra)) < 1e-9);
  assert.equal(estimate(setup, { worst: 119, fps: 119.9 }, [1280, 720]).fps, 120);
  assert.equal(estimate({ ...setup, shader: 'Unknown' }, { worst: 90, fps: 100 }, [1920, 1080]), null);
});

test('a target inside launch noise is never promised', () => {
  assert.equal(holds(92.8, 90), 'close');
  assert.equal(holds(88.9, 90), 'close');
  assert.equal(holds(93.1, 90), 'yes');
  assert.equal(holds(86.9, 90), 'no');
});

test('the divider settles at the same place at any refresh rate', () => {
  for (const rate of [60, 120, 24]) {
    const state = { x: 0, v: 0 };
    let steps = 0;
    while (!spring(state, 50, 1 / rate) && steps < 1000) steps++;
    assert.equal(state.x, 50);
    assert.ok(steps / rate < 1.2, `${steps / rate} s at ${rate} Hz`);
  }
});
