// GLSL for the WebGL view. Surface texture, corona and haze are artistic; limb darkening follows I(mu) = 1 - u(1 - mu).

export const NOISE = `
  float hash(vec3 p) { p = fract(p * 0.3183099 + 0.1); p *= 17.0; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
  float noise(vec3 x) {
    vec3 i = floor(x), f = fract(x); f = f * f * (3.0 - 2.0 * f);
    return mix(mix(mix(hash(i), hash(i + vec3(1,0,0)), f.x), mix(hash(i + vec3(0,1,0)), hash(i + vec3(1,1,0)), f.x), f.y),
               mix(mix(hash(i + vec3(0,0,1)), hash(i + vec3(1,0,1)), f.x), mix(hash(i + vec3(0,1,1)), hash(i + vec3(1,1,1)), f.x), f.y), f.z);
  }
  float fbm(vec3 p) { float a = 0.5, s = 0.0; for (int k = 0; k < 4; k++) { s += a * noise(p); p *= 2.03; a *= 0.5; } return s; }`;

export const starVS = `
  varying vec3 vN, vObj, vView;
  void main() {
    vObj = normalize(position);
    vec4 mv = modelViewMatrix * vec4(position, 1.0);
    vN = normalize(normalMatrix * normal); vView = normalize(-mv.xyz);
    gl_Position = projectionMatrix * mv;
  }`;

export const starFS = `
  uniform vec3 uColor; uniform float uTime, uHeat, uLimb, uGain, uGran;
  varying vec3 vN, vObj, vView;
  void main() {
    float mu = clamp(dot(normalize(vN), normalize(vView)), 0.0, 1.0);
    float limb = 1.0 - uLimb * (1.0 - mu);
    vec3 q = vObj * 4.0; q += 0.6 * vec3(fbm(q + uTime * 0.03), fbm(q + 7.1), 0.0);
    float cells = fbm(q * 2.2 + uTime * 0.05);
    float surf = 1.0 + uGran * (cells - 0.5);
    vec3 limbTint = mix(vec3(1.0, 0.9, 0.82), vec3(1.0), smoothstep(0.0, 0.6, mu));   // the limb is cooler, so redder
    float heat = uHeat * pow(max(vObj.x, 0.0), 2.0);                                  // local +x points at the companion
    vec3 c = uColor * uGain * limb * surf * limbTint + vec3(1.0, 0.86, 0.7) * heat * limb;
    gl_FragColor = vec4(c, 1.0);
  }`;

export const quadVS = `varying vec2 vUv; void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`;

export const coronaFS = `
  uniform vec3 uColor; uniform float uTime, uStrength, uStreak; uniform vec2 uHalf; varying vec2 vUv;
  void main() {
    vec2 p = (vUv - 0.5) * 2.0 * uHalf;                 // in stellar radii
    float r = length(p), ang = atan(p.y, p.x);
    float rays = 0.55 + 0.9 * fbm(vec3(cos(ang) * 2.5, sin(ang) * 2.5, r * 0.35 - uTime * 0.12));
    float corona = 0.55 * exp(-max(r - 1.0, 0.0) * 3.2) * rays * smoothstep(0.45, 0.8, r);
    float halo = 0.05 * exp(-max(r - 1.0, 0.0) * 1.1);
    float streak = uStreak * exp(-abs(p.y) * 6.0) * exp(-abs(p.x) * 0.2);
    vec3 c = uColor * (corona + halo) + vec3(0.62, 0.74, 1.0) * streak;
    gl_FragColor = vec4(c * uStrength, 1.0);
  }`;

export const hazeFS = `
  uniform mat4 uTilt; varying vec3 vDir;
  void main() {
    vec3 d = (uTilt * vec4(vDir, 0.0)).xyz;
    float band = exp(-pow(d.z / 0.16, 2.0));
    float dust = fbm(d * 5.0);
    vec3 c = mix(vec3(0.04, 0.05, 0.09), vec3(0.10, 0.09, 0.11), dust) * band * (0.5 + 0.6 * dust);
    gl_FragColor = vec4(c, 1.0);
  }`;
