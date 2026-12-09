/* Three.js visuals for The Agent Trio.
 *
 * - A fixed particle starfield behind the whole app.
 * - Two live "agent constellations": three agent orbs around a planning core.
 *   Nodes glow when an agent is working, turn green when done, and fire a
 *   red pulse back to the Workhorse when the Devil's Advocate rejects a draft.
 *
 * Everything is decorative: if WebGL or Three.js is unavailable the app keeps
 * working and the CSS gradient background takes over.
 */
(function () {
  "use strict";

  const noop = () => {};
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  if (!window.THREE) {
    window.AgentTrio3D = { available: false, setAgent: noop, pulse: noop, reset: noop };
    return;
  }

  const THREE = window.THREE;

  const AGENT_DEFS = {
    mastermind: { position: [-1.7, 1.05, 0], color: 0xa78bfa },
    workhorse: { position: [1.7, 1.05, 0], color: 0x22d3ee },
    advocate: { position: [0, -1.5, 0], color: 0xfb7185 },
  };
  const GREEN = new THREE.Color(0x34d399);
  const RED = new THREE.Color(0xfb7185);

  function glowTexture() {
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = 128;
    const ctx = canvas.getContext("2d");
    const gradient = ctx.createRadialGradient(64, 64, 0, 64, 64, 64);
    gradient.addColorStop(0, "rgba(255,255,255,1)");
    gradient.addColorStop(0.22, "rgba(255,255,255,.55)");
    gradient.addColorStop(0.55, "rgba(255,255,255,.12)");
    gradient.addColorStop(1, "rgba(255,255,255,0)");
    ctx.fillStyle = gradient;
    ctx.fillRect(0, 0, 128, 128);
    return new THREE.CanvasTexture(canvas);
  }

  const GLOW = glowTexture();

  function makeRenderer(canvas) {
    const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.8));
    renderer.setClearColor(0x000000, 0);
    return renderer;
  }

  function observeSize(canvas, onResize) {
    const resize = () => {
      const width = canvas.clientWidth || 1;
      const height = canvas.clientHeight || 1;
      onResize(width, height);
    };
    resize();
    if ("ResizeObserver" in window) {
      new ResizeObserver(resize).observe(canvas);
    }
    window.addEventListener("resize", resize);
  }

  function observeVisibility(canvas, state) {
    if (!("IntersectionObserver" in window)) return;
    new IntersectionObserver(
      (entries) => {
        state.visible = entries[0].isIntersecting;
      },
      { threshold: 0.02 }
    ).observe(canvas);
  }

  class Starfield {
    constructor(canvas) {
      this.canvas = canvas;
      this.renderer = makeRenderer(canvas);
      this.scene = new THREE.Scene();
      this.camera = new THREE.PerspectiveCamera(55, 1, 0.1, 100);
      this.camera.position.z = 8;
      this.mouse = { x: 0, y: 0 };
      this.visible = true;

      const count = 850;
      const positions = new Float32Array(count * 3);
      const colors = new Float32Array(count * 3);
      const color = new THREE.Color();
      for (let i = 0; i < count; i += 1) {
        const radius = 4 + Math.random() * 10;
        const theta = Math.random() * Math.PI * 2;
        const phi = Math.acos(2 * Math.random() - 1);
        positions[i * 3] = radius * Math.sin(phi) * Math.cos(theta);
        positions[i * 3 + 1] = radius * Math.sin(phi) * Math.sin(theta) * 0.65;
        positions[i * 3 + 2] = radius * Math.cos(phi) - 5;
        color.setHSL(0.6 + Math.random() * 0.16, 0.65, 0.55 + Math.random() * 0.35);
        colors[i * 3] = color.r;
        colors[i * 3 + 1] = color.g;
        colors[i * 3 + 2] = color.b;
      }
      const geometry = new THREE.BufferGeometry();
      geometry.setAttribute("position", new THREE.BufferAttribute(positions, 3));
      geometry.setAttribute("color", new THREE.BufferAttribute(colors, 3));
      this.points = new THREE.Points(
        geometry,
        new THREE.PointsMaterial({
          size: 0.05,
          vertexColors: true,
          transparent: true,
          opacity: 0.85,
          depthWrite: false,
          blending: THREE.AdditiveBlending,
        })
      );
      this.scene.add(this.points);

      window.addEventListener("pointermove", (event) => {
        this.mouse.x = (event.clientX / window.innerWidth) * 2 - 1;
        this.mouse.y = -((event.clientY / window.innerHeight) * 2 - 1);
      });

      observeSize(canvas, (w, h) => {
        this.renderer.setSize(w, h, false);
        this.camera.aspect = w / h;
        this.camera.updateProjectionMatrix();
      });
      observeVisibility(canvas, this);
      this.loop();
    }

    loop() {
      requestAnimationFrame(() => this.loop());
      if (document.hidden || !this.visible) return;
      if (!reducedMotion) {
        this.points.rotation.y += 0.00035;
        this.points.rotation.x += 0.00008;
      }
      this.camera.position.x += (this.mouse.x * 0.55 - this.camera.position.x) * 0.02;
      this.camera.position.y += (this.mouse.y * 0.35 - this.camera.position.y) * 0.02;
      this.camera.lookAt(0, 0, 0);
      this.renderer.render(this.scene, this.camera);
    }
  }

  class Constellation {
    constructor(canvas, options = {}) {
      this.canvas = canvas;
      this.compact = Boolean(options.compact);
      this.renderer = makeRenderer(canvas);
      this.scene = new THREE.Scene();
      this.camera = new THREE.PerspectiveCamera(42, 1, 0.1, 100);
      this.camera.position.z = this.compact ? 6.8 : 6.1;
      this.mouse = { x: 0, y: 0 };
      this.visible = true;
      this.pulses = [];
      this.edges = new Map();
      this.nodes = {};

      this.group = new THREE.Group();
      this.group.rotation.x = -0.06;
      this.scene.add(this.group);

      const coreGeometry = new THREE.IcosahedronGeometry(0.42, 1);
      this.core = new THREE.Mesh(
        coreGeometry,
        new THREE.MeshBasicMaterial({
          color: 0xc4b5fd,
          wireframe: true,
          transparent: true,
          opacity: 0.72,
        })
      );
      this.group.add(this.core);
      const coreGlow = new THREE.Sprite(
        new THREE.SpriteMaterial({
          map: GLOW,
          color: 0x8b5cf6,
          transparent: true,
          opacity: 0.42,
          depthWrite: false,
          blending: THREE.AdditiveBlending,
        })
      );
      coreGlow.scale.set(2.1, 2.1, 1);
      this.group.add(coreGlow);

      Object.entries(AGENT_DEFS).forEach(([name, def], index) => {
        const group = new THREE.Group();
        group.position.fromArray(def.position);
        const base = new THREE.Vector3().fromArray(def.position);
        const color = new THREE.Color(def.color);

        const mesh = new THREE.Mesh(
          new THREE.SphereGeometry(0.25, 32, 32),
          new THREE.MeshBasicMaterial({ color: def.color })
        );
        group.add(mesh);

        const glow = new THREE.Sprite(
          new THREE.SpriteMaterial({
            map: GLOW,
            color: def.color,
            transparent: true,
            opacity: 0.6,
            depthWrite: false,
            blending: THREE.AdditiveBlending,
          })
        );
        glow.scale.set(1.55, 1.55, 1);
        group.add(glow);

        const ring = new THREE.Mesh(
          new THREE.RingGeometry(0.34, 0.36, 48),
          new THREE.MeshBasicMaterial({
            color: def.color,
            transparent: true,
            opacity: 0.35,
            side: THREE.DoubleSide,
            depthWrite: false,
          })
        );
        group.add(ring);

        this.group.add(group);
        this.nodes[name] = {
          group,
          mesh,
          glow,
          ring,
          base,
          color,
          state: "idle",
          offset: index * 2.1,
        };
      });

      this.addEdge("mastermind", "workhorse", 0.35);
      this.addEdge("workhorse", "advocate", 0.65);
      this.addEdge("advocate", "workhorse", -0.85);

      this.travelers = [];
      this.edges.forEach((edge, key) => {
        if (key === "advocate->workhorse") return;
        for (let i = 0; i < 2; i += 1) {
          const mesh = new THREE.Mesh(
            new THREE.SphereGeometry(0.035, 10, 10),
            new THREE.MeshBasicMaterial({
              color: 0xffffff,
              transparent: true,
              opacity: 0.85,
              blending: THREE.AdditiveBlending,
              depthWrite: false,
            })
          );
          this.group.add(mesh);
          this.travelers.push({ mesh, curve: edge.curve, t: Math.random(), speed: 0.1 + i * 0.05 });
        }
      });

      canvas.addEventListener("pointermove", (event) => {
        const rect = canvas.getBoundingClientRect();
        this.mouse.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
        this.mouse.y = -(((event.clientY - rect.top) / rect.height) * 2 - 1);
      });
      canvas.addEventListener("pointerleave", () => {
        this.mouse.x = 0;
        this.mouse.y = 0;
      });

      observeSize(canvas, (w, h) => {
        this.renderer.setSize(w, h, false);
        this.camera.aspect = w / h;
        this.camera.updateProjectionMatrix();
      });
      observeVisibility(canvas, this);
      this.clock = new THREE.Clock();
      this.time = 0;
      this.loop();
    }

    addEdge(from, to, bend) {
      const start = new THREE.Vector3().fromArray(AGENT_DEFS[from].position);
      const end = new THREE.Vector3().fromArray(AGENT_DEFS[to].position);
      const mid = start.clone().lerp(end, 0.5);
      mid.z += bend;
      mid.y += bend * 0.15;
      const curve = new THREE.QuadraticBezierCurve3(start, mid, end);
      const geometry = new THREE.BufferGeometry().setFromPoints(curve.getPoints(56));
      const material = new THREE.LineBasicMaterial({
        color: 0x8b9cf9,
        transparent: true,
        opacity: 0.22,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      });
      const line = new THREE.Line(geometry, material);
      this.group.add(line);
      this.edges.set(`${from}->${to}`, { curve, line });
    }

    setAgent(agent, state) {
      const node = this.nodes[agent];
      if (node) node.state = state || "idle";
    }

    reset() {
      Object.values(this.nodes).forEach((node) => {
        node.state = "idle";
      });
    }

    pulse(from, to, color = 0xfb7185) {
      const edge = this.edges.get(`${from}->${to}`) || this.edges.get(`${to}->${from}`);
      if (!edge) return;
      const mesh = new THREE.Mesh(
        new THREE.SphereGeometry(0.075, 12, 12),
        new THREE.MeshBasicMaterial({
          color,
          transparent: true,
          opacity: 0.95,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        })
      );
      this.group.add(mesh);
      this.pulses.push({ mesh, curve: edge.curve, t: 0 });
    }

    loop() {
      requestAnimationFrame(() => this.loop());
      if (document.hidden || !this.visible) return;
      const delta = Math.min(this.clock.getDelta(), 0.06);
      this.time += delta;
      const t = this.time;
      const motion = reducedMotion ? 0 : 1;

      this.group.rotation.y = Math.sin(t * 0.22) * 0.12 * motion + this.mouse.x * 0.12;
      this.group.rotation.x = -0.06 + this.mouse.y * 0.08;
      this.core.rotation.x += delta * 0.22 * motion;
      this.core.rotation.y += delta * 0.3 * motion;

      Object.values(this.nodes).forEach((node) => {
        const active = node.state === "active";
        const done = node.state === "done";
        const revise = node.state === "revise";
        const targetScale = active ? 1.28 : done ? 1.08 : revise ? 1.2 : 1;
        const next = node.group.scale.x + (targetScale - node.group.scale.x) * 0.08;
        node.group.scale.setScalar(next);
        node.group.position.y = node.base.y + Math.sin(t * 1.1 + node.offset) * 0.07 * motion;

        const targetColor = done ? GREEN : revise ? RED : node.color;
        node.mesh.material.color.lerp(targetColor, 0.08);
        node.glow.material.color.lerp(targetColor, 0.08);
        node.ring.material.color.lerp(targetColor, 0.08);
        node.glow.material.opacity = active ? 0.95 : done ? 0.8 : 0.55;
        node.ring.material.opacity = active ? 0.8 : 0.35;
        node.ring.rotation.z += delta * (active ? 1.5 : 0.3) * motion;
      });

      this.travelers.forEach((traveler) => {
        traveler.t = (traveler.t + delta * traveler.speed * motion) % 1;
        traveler.mesh.position.copy(traveler.curve.getPointAt(traveler.t));
      });

      for (let i = this.pulses.length - 1; i >= 0; i -= 1) {
        const pulse = this.pulses[i];
        pulse.t += delta * 0.85;
        if (pulse.t >= 1) {
          this.group.remove(pulse.mesh);
          pulse.mesh.geometry.dispose();
          pulse.mesh.material.dispose();
          this.pulses.splice(i, 1);
          continue;
        }
        pulse.mesh.position.copy(pulse.curve.getPointAt(Math.min(pulse.t, 1)));
        pulse.mesh.scale.setScalar(1 + Math.sin(pulse.t * Math.PI) * 1.2);
      }

      this.renderer.render(this.scene, this.camera);
    }
  }

  function safe(factory) {
    try {
      return factory();
    } catch (error) {
      console.warn("3D scene unavailable:", error);
      return null;
    }
  }

  const starfield = safe(() => new Starfield(document.getElementById("bg3d")));
  const hero = safe(() => new Constellation(document.getElementById("agent3d")));
  const room = safe(() => new Constellation(document.getElementById("room3d"), { compact: true }));

  window.AgentTrio3D = {
    available: Boolean(starfield || hero || room),
    setAgent(agent, state) {
      [hero, room].forEach((scene) => scene && scene.setAgent(agent, state));
    },
    pulse(from, to, color) {
      [hero, room].forEach((scene) => scene && scene.pulse(from, to, color));
    },
    reset() {
      [hero, room].forEach((scene) => scene && scene.reset());
    },
  };
})();