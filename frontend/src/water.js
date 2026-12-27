const CORNERS = `#version 300 es
in vec2 corner;
out vec2 uv;
void main() {
  uv = corner * .5 + .5;
  gl_Position = vec4(corner, 0, 1);
}`;

// Each texel holds height, speed and dye (0 gold, 1 green).
const RIPPLE = `#version 300 es
precision highp float;
in vec2 uv;
out vec4 next;
uniform sampler2D field;
uniform vec2 texel;
uniform float aspect, dye;
uniform vec4 drop;
void main() {
  vec4 here = texture(field, uv);
  vec4 left = texture(field, uv - vec2(texel.x, 0)), right = texture(field, uv + vec2(texel.x, 0));
  vec4 below = texture(field, uv - vec2(0, texel.y)), above = texture(field, uv + vec2(0, texel.y));
  vec4 around = (left + right + below + above) * .25;
  float speed = (here.y + (around.x - here.x) * 1.2) * .992;
  float height = mix(here.x + speed, around.x, .015) * .9985;
  vec2 slope = vec2(right.x - left.x, above.x - below.x);
  float ink = mix(texture(field, uv - slope * .02).z, around.z, .5);
  vec2 away = (uv - drop.xy) * vec2(aspect, 1);
  float far = dot(away, away) / (drop.z * drop.z), near = exp(-far);
  height -= drop.w * near * (1. - far);
  ink = mix(ink, dye, clamp(near * drop.w * 5., 0., 1.));
  next = vec4(height, speed, ink, 1);
}`;

const SWELL = `
float swell(vec2 at) {
  at += .5 * vec2(sin(at.y * 1.6 + time * .31), sin(at.x * 1.4 - time * .27));
  at += .3 * vec2(sin(at.y * 2.9 - time * .23), cos(at.x * 2.6 + time * .29));
  at += .16 * vec2(sin(at.y * 5.7 + time * .37), cos(at.x * 5.1 - time * .33));
  return sin(at.x * 2.4 + at.y * 1.5 + time * .17);
}`;

// Slopes are worked out on the small grid, so the full-size pass stays cheap.
const SLOPE = `#version 300 es
precision highp float;
in vec2 uv;
out vec4 slope;
uniform sampler2D field;
uniform float aspect, time;
${SWELL}
float surface(vec2 at) {
  return swell(vec2(at.x * aspect, at.y * 1.6) * 1.5) * .17 + texture(field, at).x;
}
void main() {
  const float STEP = .004;
  vec2 x = vec2(STEP / aspect, 0), y = vec2(0, STEP);
  slope = vec4(surface(uv + x) - surface(uv - x), surface(uv + y) - surface(uv - y), 0, 0) / (2. * STEP);
}`;

const LIGHT = `#version 300 es
precision highp float;
in vec2 uv;
out vec4 pixel;
uniform sampler2D field, slopes;
uniform float aspect, time, level, slosh;
const vec3 GOLD = vec3(1., .77, .13), GREEN = vec3(.08, .78, .4);
${SWELL}
void main() {
  vec3 normal = normalize(vec3(-texture(slopes, uv).xy * 1.5, 1));
  vec4 here = texture(field, uv);
  vec3 tint = mix(GOLD, GREEN, smoothstep(.1, .9, here.z));

  vec3 mirror = reflect(vec3(0, 0, -1), normal);
  float facing = mirror.y + mirror.x * .35;
  float window = smoothstep(.25, .75, facing) * smoothstep(1.25, .7, facing);
  float strip = exp(-pow((mirror.x - mirror.y * .5 + .72) * 5., 2.));
  float spark = pow(max(dot(normal, normalize(vec3(-.3, .5, .8))), 0.), 220.);
  vec3 color = tint * tint * (mix(.03, .1, here.z) + .16 * (1. - normal.z)) + tint * (window * (.45 + .5 * normal.z * normal.z) + strip * .4);
  color += vec3(1., .94, .78) * (spark * .55 + pow(window, 6.) * .12);

  float wave = swell(vec2(uv.x * aspect * 1.4, .4)) * .012 + texture(field, vec2(uv.x, clamp(level, .02, .98))).x * .1;
  float line = level + wave * smoothstep(0., .06, level) + slosh * sin(uv.x * 5. + time * 2.);
  float depth = line - uv.y;
  float wet = smoothstep(-.0015, .0015, depth);
  color *= mix(.72, 1., exp(-max(depth, 0.) * 2.2));
  color += tint * exp(-max(depth, 0.) * 130.) * .9;
  pixel = vec4(color * wet, wet);
}`;

const STILL = [0, 0, 1, 0];
const STEP = 1 / 120;
const SETTLED = 10 / STEP;

export function createWater(canvas) {
  const water = { level: 0.4, drop() {}, stop() {} };
  const gl = canvas.getContext("webgl2", { antialias: false, powerPreference: "high-performance" });
  const precise = gl?.getExtension("EXT_color_buffer_float") && gl.getExtension("OES_texture_float_linear");
  if (!precise && !gl?.getExtension("EXT_color_buffer_float") && !gl?.getExtension("EXT_color_buffer_half_float")) return water;

  const calm = matchMedia("(prefers-reduced-motion: reduce)");
  const drops = [];
  let aspect, width, height, front, back, slopes, frame;
  let level = 0, speed = 0, last = performance.now(), owed = 0, clock = 20, stirred = 0, shown, seen = [0, 0];

  function program(source) {
    const made = gl.createProgram();
    for (const [type, code] of [[gl.VERTEX_SHADER, CORNERS], [gl.FRAGMENT_SHADER, source]]) {
      const shader = gl.createShader(type);
      gl.shaderSource(shader, code);
      gl.compileShader(shader);
      gl.attachShader(made, shader);
    }
    gl.bindAttribLocation(made, 0, "corner");
    gl.linkProgram(made);
    if (!gl.getProgramParameter(made, gl.LINK_STATUS)) console.error(gl.getProgramInfoLog(made));
    const found = {};
    return [made, (name) => (found[name] ??= gl.getUniformLocation(made, name))];
  }
  const [ripple, rippleAt] = program(RIPPLE);
  const [slope, slopeAt] = program(SLOPE);
  const [light, lightAt] = program(LIGHT);

  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  gl.enableVertexAttribArray(0);
  gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);

  function pool() {
    const texture = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, texture);
    gl.texImage2D(gl.TEXTURE_2D, 0, precise ? gl.RGBA32F : gl.RGBA16F, width, height, 0, gl.RGBA, precise ? gl.FLOAT : gl.HALF_FLOAT, null);
    for (const side of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, side, gl.CLAMP_TO_EDGE);
    for (const size of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, size, gl.LINEAR);
    const buffer = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, buffer);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, texture, 0);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    return { texture, buffer };
  }

  function resize() {
    // A phone's address bar sliding away isn't worth a new pool.
    if (innerWidth === seen[0] && Math.abs(innerHeight - seen[1]) < seen[1] * 0.2) return;
    seen = [innerWidth, innerHeight];
    shown = null;
    const sharpness = Math.min(devicePixelRatio, 1.25);
    canvas.width = innerWidth * sharpness;
    canvas.height = innerHeight * sharpness;
    aspect = innerWidth / innerHeight;
    height = 300;
    width = Math.round(height * aspect);
    for (const old of [front, back, slopes]) {
      gl.deleteTexture(old?.texture ?? null);
      gl.deleteFramebuffer(old?.buffer ?? null);
    }
    front = pool();
    back = pool();
    slopes = pool();
  }

  function stir() {
    const { at, green } = drops.shift() ?? { at: STILL, green: false };
    gl.useProgram(ripple);
    gl.bindFramebuffer(gl.FRAMEBUFFER, back.buffer);
    gl.viewport(0, 0, width, height);
    gl.bindTexture(gl.TEXTURE_2D, front.texture);
    gl.uniform2f(rippleAt("texel"), 1 / width, 1 / height);
    gl.uniform1f(rippleAt("aspect"), aspect);
    gl.uniform1f(rippleAt("dye"), green ? 1 : 0);
    gl.uniform4fv(rippleAt("drop"), at);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    [front, back] = [back, front];
  }

  function move() {
    if (stirred > 0) {
      stirred--;
      stir();
    }
    speed += (water.level - level) * 0.0009;
    speed *= 0.965;
    level += speed;
    if (!water.level && level < 0.002) level = speed = 0;
  }

  function draw(now) {
    frame = requestAnimationFrame(draw);
    const passed = Math.min((now - last) / 1000, 0.05);
    last = now;
    if (level === shown && !level && !water.level) return;
    if (calm.matches) {
      level = water.level;
      speed = 0;
      drops.length = 0;
      if (level === shown) return;
    } else {
      clock += passed;
      for (owed += passed; owed >= STEP; owed -= STEP) move();
    }
    shown = level;
    gl.useProgram(slope);
    gl.bindFramebuffer(gl.FRAMEBUFFER, slopes.buffer);
    gl.viewport(0, 0, width, height);
    gl.bindTexture(gl.TEXTURE_2D, front.texture);
    gl.uniform1f(slopeAt("aspect"), aspect);
    gl.uniform1f(slopeAt("time"), clock);
    gl.drawArrays(gl.TRIANGLES, 0, 3);

    gl.useProgram(light);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.activeTexture(gl.TEXTURE1);
    gl.bindTexture(gl.TEXTURE_2D, slopes.texture);
    gl.activeTexture(gl.TEXTURE0);
    gl.uniform1i(lightAt("slopes"), 1);
    gl.uniform1f(lightAt("aspect"), aspect);
    gl.uniform1f(lightAt("time"), clock);
    gl.uniform1f(lightAt("level"), level);
    gl.uniform1f(lightAt("slosh"), Math.min(Math.abs(speed) * 6, 0.03));
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }

  water.drop = (x, y, strength, size = 0.04, green = false) => {
    if (!level && !water.level) return;
    stirred = SETTLED;
    if (drops.length < 24) drops.push({ at: [x, y, size, strength], green });
  };
  const touch = ({ clientX, clientY, movementX, movementY }) => {
    const push = Math.min(Math.hypot(movementX, movementY) / 400, 0.05);
    if (push) water.drop(clientX / innerWidth, 1 - clientY / innerHeight, push, 0.03);
  };

  resize();
  addEventListener("resize", resize);
  addEventListener("pointermove", touch, { passive: true });
  frame = requestAnimationFrame(draw);
  water.stop = () => {
    cancelAnimationFrame(frame);
    removeEventListener("resize", resize);
    removeEventListener("pointermove", touch);
  };
  return water;
}
