/* ==========================================================================
   FEASTLY — Three.js + Custom GLSL WebGL Fire Shader Stage
   FBM Turbulence · Converging Streams · Circular Ring Fire · Heat Distortion
   ========================================================================== */
(function () {
  const VERTEX_SHADER = `
    varying vec2 vUv;
    void main() {
      vUv = uv;
      gl_Position = vec4(position.xy, 0.0, 1.0);
    }
  `;

  const FRAGMENT_SHADER = `
    precision highp float;
    varying vec2 vUv;

    uniform float uTime;
    uniform vec2 uRes;
    uniform float uLowQuality;

    // Scene-driven uniforms (0..1+)
    uniform float uSmoke;        // Scene 1+: Crimson smoke & darkness
    uniform float uCharcoal;     // Scene 1+: Bottom burning charcoal bed
    uniform float uStreams;      // Scene 2: Left/right fire streams converging (0..1)
    uniform float uRingProgress; // Scene 3: Circular path formation around logo (0..1)
    uniform float uRingBurn;     // Scene 3-5: Active circular ring fire aura
    uniform float uCoreFlame;    // Scene 3-5: Central flame & glow inside ring
    uniform float uDistort;      // Heat distortion intensity
    uniform float uDissolve;     // Scene 6: Dissolve to sparks & obsidian
    uniform vec2 uLogoCenter;    // Normalized logo center (0.5, ~0.58)
    uniform float uRingRadius;   // Normalized ring radius in aspect-corrected space

    vec2 hash2(vec2 p) {
      p = vec2(dot(p, vec2(127.1, 311.7)), dot(p, vec2(269.5, 183.3)));
      return -1.0 + 2.0 * fract(sin(p) * 43758.5453123);
    }

    // Smooth 2D gradient noise (no square/diamond lattice artifacts)
    float noise(vec2 p) {
      vec2 i = floor(p);
      vec2 f = fract(p);
      vec2 u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);

      float a = dot(hash2(i + vec2(0.0, 0.0)), f - vec2(0.0, 0.0));
      float b = dot(hash2(i + vec2(1.0, 0.0)), f - vec2(1.0, 0.0));
      float c = dot(hash2(i + vec2(0.0, 1.0)), f - vec2(0.0, 1.0));
      float d = dot(hash2(i + vec2(1.0, 1.0)), f - vec2(1.0, 1.0));

      return 0.5 + 0.5 * mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
    }

    float fbm(vec2 p) {
      float sum = 0.0;
      float amp = 0.5;
      mat2 rot = mat2(0.8, 0.6, -0.6, 0.8);
      int octaves = uLowQuality > 0.5 ? 3 : 5;
      for (int i = 0; i < 5; i++) {
        if (i >= octaves) break;
        sum += amp * noise(p);
        p = rot * p * 2.03;
        amp *= 0.5;
      }
      return sum;
    }

    // Temperature gradient from Pure Black -> Crimson -> Fire Red -> Flame Orange -> Molten Gold -> Warm White
    vec3 firePalette(float t) {
      vec3 cBlack     = vec3(0.0,    0.0,    0.0);
      vec3 cDarkCrim  = vec3(0.2627, 0.0,    0.0314); // #430008
      vec3 cCrimson   = vec3(0.6275, 0.0,    0.0706); // #A00012
      vec3 cFireRed   = vec3(1.0,    0.1451, 0.0);    // #FF2500
      vec3 cFlameOrg  = vec3(1.0,    0.3490, 0.0);    // #FF5900
      vec3 cMoltenGld = vec3(1.0,    0.7020, 0.0);    // #FFB300
      vec3 cHotGold   = vec3(1.0,    0.8353, 0.5020); // #FFD580
      vec3 cWarmWhite = vec3(1.0,    0.9529, 0.8627); // #FFF3DC

      vec3 col = cBlack;
      col = mix(col, cDarkCrim,  smoothstep(0.02, 0.16, t));
      col = mix(col, cCrimson,   smoothstep(0.14, 0.30, t));
      col = mix(col, cFireRed,   smoothstep(0.28, 0.46, t));
      col = mix(col, cFlameOrg,  smoothstep(0.44, 0.62, t));
      col = mix(col, cMoltenGld, smoothstep(0.60, 0.78, t));
      col = mix(col, cHotGold,   smoothstep(0.76, 0.92, t));
      col = mix(col, cWarmWhite, smoothstep(0.90, 1.08, t));
      return col;
    }

    void main() {
      vec2 uv = vUv;
      float aspect = uRes.x / max(uRes.y, 1.0);
      vec2 p = vec2((uv.x - uLogoCenter.x) * aspect, uv.y - uLogoCenter.y);

      // Heat distortion field rising upward
      float heatN = fbm(vec2(p.x * 5.2, uv.y * 5.5 - uTime * 3.4));
      vec2 dUv = uv + vec2((heatN - 0.5) * 0.032 * uDistort, (heatN - 0.5) * 0.014 * uDistort);
      vec2 dp = vec2((dUv.x - uLogoCenter.x) * aspect, dUv.y - uLogoCenter.y);

      // 1. Crimson smoke atmosphere
      float smokeN = fbm(vec2(dp.x * 1.9 + uTime * 0.08, dUv.y * 2.2 - uTime * 0.48));
      float smokeMask = smoothstep(0.32, 0.85, smokeN) * smoothstep(0.0, 0.45, dUv.y) * smoothstep(1.0, 0.18, dUv.y);
      float smokeAmt = smokeMask * uSmoke * (1.0 - uDissolve * 0.9);

      // 2. Burning charcoal bed along the bottom
      float coalNoise = fbm(vec2(dUv.x * 14.0, dUv.y * 24.0 - uTime * 0.4));
      float bottomMask = exp(-pow(dUv.y / 0.13, 2.0));
      float charcoalFire = bottomMask * smoothstep(0.28, 0.78, coalNoise) * uCharcoal * (1.0 - uDissolve * 0.85);

      // 3. Scene 2: Two opposing streams of fire converging from left & right sides to center
      float streamTravel = clamp(uStreams, 0.0, 1.0);
      float streamFadeOut = smoothstep(1.0, 0.0, max(0.0, uRingProgress - 0.25) * 1.3);
      float streamX = mix(0.85 * aspect, 0.02, streamTravel);
      float streamY = mix(-0.36, 0.0, pow(streamTravel, 0.85));
      float turbS = fbm(vec2(dp.x * 4.4, dp.y * 4.8 - uTime * 3.8));

      float leftDist = length(vec2((dp.x + streamX) * 0.78, (dp.y - streamY) * 1.65));
      float rightDist = length(vec2((dp.x - streamX) * 0.78, (dp.y - streamY) * 1.65));
      float streamsHeat = (exp(-leftDist * leftDist * 11.0) + exp(-rightDist * rightDist * 11.0))
        * (0.45 + 0.85 * turbS) * smoothstep(0.02, 0.22, streamTravel) * streamFadeOut;

      // Bottom ground flame ignition feeding the streams
      float groundFlameTurb = fbm(vec2(dp.x * 3.8, dUv.y * 5.2 - uTime * 3.1));
      float groundIgnition = exp(-pow(dUv.y / 0.22, 2.0)) * exp(-dp.x * dp.x * 0.8)
        * groundFlameTurb * uStreams * (1.0 - uDissolve * 0.9);

      // 4. Scene 3-5: Circular path flame ring around FEASTLY logo
      float dist = length(dp);
      float angle = atan(dp.x, dp.y); // 0 at top, clockwise (-PI..PI)
      float normAngle = mod(angle + 6.2831853, 6.2831853) / 6.2831853; // 0..1 from top clockwise
      float arcReveal = mix(
        smoothstep(normAngle - 0.08, normAngle + 0.03, uRingProgress * 1.06),
        1.0,
        smoothstep(0.90, 1.0, uRingProgress)
      );
      float ringBand = exp(-pow((dist - uRingRadius) / 0.032, 2.0));
      float ringTurb = fbm(vec2(dp.x * 8.5, dp.y * 8.5 - uTime * 3.6));
      float ringFire = ringBand * arcReveal * (0.45 + 0.85 * ringTurb) * uRingBurn;

      // Outer radiant halo around the circular ring
      float haloBand = exp(-pow((dist - uRingRadius) / 0.14, 2.0));
      float ringHalo = haloBand * uRingBurn * (0.25 + 0.35 * ringTurb);

      // 5. Central flame gathering inside ring
      float innerMask = exp(-pow(dist / max(uRingRadius * 0.72, 0.05), 2.2));
      float innerTurb = fbm(vec2(dp.x * 6.5, dp.y * 7.2 - uTime * 4.2));
      float centerFlame = innerMask * (0.4 + 0.85 * innerTurb) * uCoreFlame;

      // Combine all fire energy & apply Scene 6 dissolve into sparks/obsidian
      float totalHeat = charcoalFire * 0.65
        + groundIgnition * 0.85
        + streamsHeat * 1.15
        + ringFire * 1.15
        + ringHalo * 0.55
        + centerFlame * 0.95;

      float dissolvePattern = fbm(vec2(dp.x * 12.0, dp.y * 12.0 - uTime * 2.5));
      float dissolveCut = smoothstep(uDissolve * 0.95, uDissolve * 0.95 + 0.22, dissolvePattern + 0.16);
      totalHeat *= mix(1.0, dissolveCut * 0.35, uDissolve);

      vec3 col = firePalette(clamp(totalHeat, 0.0, 1.08));

      // Blend subtle dark crimson smoke behind/above
      vec3 smokeCol = vec3(0.2627, 0.0, 0.0314) * (0.45 + 0.55 * smokeN);
      col = max(col, smokeCol * smokeAmt * 0.85);

      // Vignette toward pure obsidian #050505
      float vig = smoothstep(1.42, 0.35, length(vec2((uv.x - 0.5) * 1.1, uv.y - 0.5)));
      col = mix(vec3(0.0196, 0.0196, 0.0196), col, vig);

      // Fade cleanly to #050505 at very end of Scene 6
      col = mix(col, vec3(0.0196, 0.0196, 0.0196), smoothstep(0.65, 1.0, uDissolve));

      gl_FragColor = vec4(col, 1.0);
    }
  `;

  window.createFeastlyFireShaderStage = function (canvas) {
    if (!canvas || typeof THREE === 'undefined') return null;

    let renderer = null;
    try {
      renderer = new THREE.WebGLRenderer({
        canvas,
        alpha: false,
        antialias: false,
        powerPreference: 'high-performance',
      });
    } catch (e) {
      return null;
    }

    const isMobile = window.innerWidth <= 768;
    const isWeakDevice = isMobile || (navigator.hardwareConcurrency && navigator.hardwareConcurrency <= 4);
    const dpr = isMobile ? 1 : Math.min(window.devicePixelRatio || 1, 1.5);
    renderer.setPixelRatio(dpr);

    const scene = new THREE.Scene();
    const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);

    const uniforms = {
      uTime: { value: 0 },
      uRes: { value: new THREE.Vector2(window.innerWidth * dpr, window.innerHeight * dpr) },
      uLowQuality: { value: isWeakDevice ? 1.0 : 0.0 },
      uSmoke: { value: 0.0 },
      uCharcoal: { value: 0.0 },
      uStreams: { value: 0.0 },
      uRingProgress: { value: 0.0 },
      uRingBurn: { value: 0.0 },
      uCoreFlame: { value: 0.0 },
      uDistort: { value: 0.0 },
      uDissolve: { value: 0.0 },
      uLogoCenter: { value: new THREE.Vector2(0.5, 0.62) },
      uRingRadius: { value: 0.14 },
    };

    const geometry = new THREE.PlaneGeometry(2, 2);
    const material = new THREE.ShaderMaterial({
      vertexShader: VERTEX_SHADER,
      fragmentShader: FRAGMENT_SHADER,
      uniforms,
      depthWrite: false,
      depthTest: false,
    });

    const mesh = new THREE.Mesh(geometry, material);
    scene.add(mesh);

    function updateLogoMetrics(logoEl) {
      const w = Math.max(window.innerWidth, 1);
      const h = Math.max(window.innerHeight, 1);
      if (logoEl) {
        const rect = logoEl.getBoundingClientRect();
        if (rect.width > 10 && rect.height > 10) {
          const cx = (rect.left + rect.width * 0.5) / w;
          const cy = 1.0 - (rect.top + rect.height * 0.5) / h;
          uniforms.uLogoCenter.value.set(cx, cy);
          uniforms.uRingRadius.value = Math.max(0.06, (rect.height * 0.45) / h);
          return;
        }
      }
      uniforms.uLogoCenter.value.set(0.5, 0.61);
      uniforms.uRingRadius.value = isMobile ? 0.105 : 0.135;
    }

    function resize(logoEl) {
      const w = window.innerWidth;
      const h = window.innerHeight;
      const scale = isMobile ? 0.72 : 1.0;
      renderer.setSize(Math.floor(w * scale), Math.floor(h * scale), false);
      uniforms.uRes.value.set(w * scale * dpr, h * scale * dpr);
      updateLogoMetrics(logoEl);
    }

    function render(elapsedSec, state) {
      uniforms.uTime.value = elapsedSec;
      uniforms.uSmoke.value = state.smoke;
      uniforms.uCharcoal.value = state.charcoal;
      uniforms.uStreams.value = state.streams;
      uniforms.uRingProgress.value = state.ringProgress;
      uniforms.uRingBurn.value = state.ringBurn;
      uniforms.uCoreFlame.value = state.coreFlame;
      uniforms.uDistort.value = state.distort;
      uniforms.uDissolve.value = state.dissolve;
      renderer.render(scene, camera);
    }

    function dispose() {
      try {
        scene.remove(mesh);
        geometry.dispose();
        material.dispose();
        renderer.dispose();
        renderer.forceContextLoss();
      } catch (e) {}
    }

    return { resize, updateLogoMetrics, render, dispose };
  };
})();
