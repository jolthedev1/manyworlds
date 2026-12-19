// Geometry QC (renderer side). After Remotion has painted a frame and taken its screenshot, and before it closes
// the page, `pageGeometry` runs inside that page and reads what the browser actually drew:
//
// - every visible text element (SVG <text> and HTML text nodes), one box per glyph in frame pixels (SVG glyphs via
//   getExtentOfChar mapped through getScreenCTM, so rotation, camera zoom and group scale are included);
// - for sample points inside each glyph's ink band, `document.elementsFromPoint` gives the real paint stack (top
//   first): whatever painted element sits ABOVE the glyph's own element is drawn over the glyph (a dotted flow line
//   through a stamp's "S"; another label). The browser's own hit test resolves z-order, clip-paths and overflow, so a
//   line under a stamp's opaque plate is not reported and a glyph a parent clips away is (it is missing from the stack);
// - what each glyph is painted ON (the first painting element below it): a line running under glyphs that have no
//   plate between them and the line, and glyphs that hang off the plate the rest of the word sits on (the
//   "$USPENDED" stamp: the word is wider than its plate, so its S sits on the dotted flow line);
// - glyphs that leave the frame, and HTML boxes whose text overflows a hidden-overflow box (cut or ellipsized).
//
// No component needs to know about it. studio/editorial/geometry_qc.py turns the json into QC findings.

/** Runs IN THE PAGE (serialized by page.evaluate): must be self-contained. */
export function pageGeometry(W, H) {
  const style = document.createElement('style');
  style.textContent = '*{pointer-events:auto !important}';
  document.head.appendChild(style);
  const r1 = (v) => Math.round(v * 10) / 10;
  const opCache = new Map();
  const opacityOf = (el) => {
    if (!el || el.nodeType !== 1) return 1;
    if (opCache.has(el)) return opCache.get(el);
    const cs = getComputedStyle(el);
    const o = cs.visibility === 'hidden' || cs.display === 'none' ? 0 : Number(cs.opacity || '1');
    const v = o * opacityOf(el.parentElement);
    opCache.set(el, v);
    return v;
  };
  const alphaOf = (c) => {
    if (!c || c === 'none' || c === 'transparent') return 0;
    if (c.startsWith('url(')) return 1;
    const m = c.match(/rgba?\(([^)]+)\)/);
    if (!m) return 1;
    const p = m[1].split(/[ ,/]+/).filter(Boolean);
    return p.length >= 4 ? Number(p[3]) : 1;
  };
  const roleOf = (el) => el.closest('[data-qc]')?.getAttribute('data-qc') ?? 'graphic';
  const nameOf = (el) => {
    const tag = el.tagName.toLowerCase();
    const carry = el.closest('[data-carry]')?.getAttribute('data-carry');
    const idEl = el.closest('[id]');
    return `${tag}${carry ? `@${carry}` : ''}${idEl && idEl.id ? `#${idEl.id}` : ''}`;
  };
  // the label a text belongs to: an explicit [data-label] group (a designed row: weekday heads, an odometer's
  // digits), else for HTML the block that sets its line (a paragraph's word spans), for SVG its own <text>
  const grpIds = new Map();
  const grpOf = (el) => {
    let g = el.closest('[data-label]');
    if (!g && el.closest('svg')) g = el.closest('text') ?? el;
    if (!g) {
      g = el;
      // up through inline boxes and the items of a row flex (words or digits laid out as one line)
      const rowFlex = (e) => {
        const cs = e && getComputedStyle(e);
        return cs && /flex/.test(cs.display) && !/column/.test(cs.flexDirection);
      };
      while (g.parentElement && (/^(inline|inline-block|contents)$/.test(getComputedStyle(g).display) || rowFlex(g.parentElement))) {
        g = g.parentElement;
      }
    }
    if (!grpIds.has(g)) grpIds.set(g, grpIds.size);
    return grpIds.get(g);
  };
  const scaleOf = (el) => {
    if (el instanceof SVGGraphicsElement) {
      const m = el.getScreenCTM();
      return m ? Math.hypot(m.a, m.b) : 1;
    }
    if (el instanceof HTMLElement && el.offsetHeight > 0) {
      const r = el.getBoundingClientRect();
      const sx = el.offsetWidth > 0 ? r.width / el.offsetWidth : Infinity;
      const s = Math.min(sx, r.height / el.offsetHeight);
      return Number.isFinite(s) && s > 0 ? s : 1;
    }
    return 1;
  };
  // a mask hides paint the hit test still finds: a masked occluder is not judged (no false "crossed")
  const maskCache = new Map();
  const maskedOf = (el) => {
    if (!el || el.nodeType !== 1 || el === document.body) return false;
    if (maskCache.has(el)) return maskCache.get(el);
    const cs = getComputedStyle(el);
    const own = (cs.maskImage && cs.maskImage !== 'none') || (cs.webkitMaskImage && cs.webkitMaskImage !== 'none') ||
      (el.getAttribute && el.getAttribute('mask'));
    const v = Boolean(own) || maskedOf(el.parentElement);
    maskCache.set(el, v);
    return v;
  };
  const SVG_SHAPES = new Set(['path', 'line', 'rect', 'circle', 'ellipse', 'polygon', 'polyline', 'image', 'use']);
  const MEDIA = new Set(['img', 'video', 'canvas', 'iframe']);
  // paint alpha of a possible occluder at a point; 0 = paints nothing there
  // what an element paints, independent of the point (cached: the same layers come back at every sample)
  const staticCache = new Map();
  const staticOf = (el) => {
    if (staticCache.has(el)) return staticCache.get(el);
    const tag = el.tagName.toLowerCase();
    const op = opacityOf(el);
    let v = {a: 0};
    if (op > 0.01 && !maskedOf(el)) {
      if (el instanceof SVGElement) {
        const cs = getComputedStyle(el);
        if (tag === 'text' || tag === 'tspan' || tag === 'textpath') {
          v = {a: op * alphaOf(cs.fill) * Number(cs.fillOpacity || '1'), kind: 'text'};
        } else if (tag === 'image' || tag === 'use') {
          v = {a: op, kind: 'shape'};
        } else if (SVG_SHAPES.has(tag)) {
          const sw = parseFloat(cs.strokeWidth || '0');
          v = {svgShape: true, op, fa: alphaOf(cs.fill) * Number(cs.fillOpacity || '1'),
            sa: sw > 0 ? alphaOf(cs.stroke) * Number(cs.strokeOpacity || '1') : 0,
            dash: cs.strokeDasharray !== 'none' ? cs.strokeDasharray : undefined, sw: r1(sw * scaleOf(el)),
            inv: el.getScreenCTM()?.inverse()};
        }
      } else if (el instanceof HTMLElement && tag !== 'html' && tag !== 'body') {
        if (MEDIA.has(tag)) v = {a: op, kind: 'media'};
        else {
          const cs = getComputedStyle(el);
          const rects = [];
          for (const n of el.childNodes) {
            if (n.nodeType !== 3 || !n.textContent.trim()) continue;
            const rg = document.createRange();
            rg.selectNodeContents(n);
            for (const q of rg.getClientRects()) rects.push([q.left, q.top, q.right, q.bottom]);
          }
          v = {html: true, op, rects, ta: op * alphaOf(cs.color),
            a: op * Math.max(alphaOf(cs.backgroundColor), cs.backgroundImage && cs.backgroundImage !== 'none' ? 0.6 : 0)};
        }
      }
    }
    staticCache.set(el, v);
    return v;
  };
  // paint alpha of a possible occluder at a point; 0 = paints nothing there
  const paintOf = (el, x, y) => {
    const v = staticOf(el);
    if (v.svgShape) {
      // which part of the shape is under the point: its fill, its stroke (a line), or both
      let {fa, sa} = v;
      if (v.inv && typeof el.isPointInFill === 'function') {
        const q = new DOMPoint(x, y).matrixTransform(v.inv);
        try {
          if (fa > 0 && !el.isPointInFill(q)) fa = 0;
          if (sa > 0 && !el.isPointInStroke(q)) sa = 0;
        } catch (e) { /* keep both */ }
      }
      return {a: v.op * Math.max(fa, sa), kind: sa > fa ? 'stroke' : 'fill', dash: sa > fa ? v.dash : undefined,
        sw: sa > fa ? v.sw : undefined};
    }
    if (v.html) {
      for (const q of v.rects) if (x >= q[0] && x <= q[2] && y >= q[1] && y <= q[3]) return {a: v.ta, kind: 'text'};
      return {a: v.a, kind: 'box'};
    }
    return v;
  };

  // ---- the text owners: SVG <text> elements and HTML text nodes (outside svg)
  const owners = [];
  for (const el of document.querySelectorAll('svg text')) {
    if (el.parentElement && el.parentElement.closest('text')) continue; // nested
    const text = (el.textContent || '').replace(/\s+/g, ' ').trim();
    if (!text) continue;
    const cs = getComputedStyle(el);
    const op = opacityOf(el) * Number(cs.fillOpacity || '1') * alphaOf(cs.fill);
    if (op < 0.15) continue;
    owners.push({el, svg: true, text, op, cs});
  }
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n = walker.nextNode(); n; n = walker.nextNode()) {
    const el = n.parentElement;
    if (!el || el.closest('svg') || /^(script|style|title)$/i.test(el.tagName)) continue;
    const text = (n.textContent || '').replace(/\s+/g, ' ').trim();
    if (!text) continue;
    const cs = getComputedStyle(el);
    const op = opacityOf(el) * alphaOf(cs.color);
    if (op < 0.15) continue;
    owners.push({el, node: n, svg: false, text, op, cs});
  }

  const texts = [];
  const hits = [];
  const backs = [];
  const occIds = new Map();
  const occluders = [];
  const elIds = new Map();
  const occOf = (el, p) => {
    // one entry per (element, what of it paints here): a plate's fill and its border are different things
    if (!elIds.has(el)) elIds.set(el, elIds.size);
    const key = `${elIds.get(el)}:${p.kind}`;
    if (!occIds.has(key)) {
      const b = el.getBoundingClientRect();
      occIds.set(key, occluders.length);
      occluders.push({el: elIds.get(el), name: nameOf(el), kind: p.kind, dash: p.dash, sw: p.sw,
        text: p.kind === 'text' ? (el.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 80) : undefined,
        role: roleOf(el), box: [r1(b.left), r1(b.top), r1(b.right), r1(b.bottom)],
        area: r1((Math.max(0, Math.min(W, b.right) - Math.max(0, b.left)) * Math.max(0, Math.min(H, b.bottom) - Math.max(0, b.top))) / (W * H) * 100) / 100});
    }
    return occIds.get(key);
  };
  const inkCtx = document.createElement('canvas').getContext('2d');
  // A glyph's ink, not its font box: canvas measureText of the one character (actualBoundingBox*), scaled by the
  // em box the browser drew and placed on its baseline. A display glyph's font box runs far past its ink ("∞" at
  // 160px: box from y 66, ink from y 98), so off-frame, clip and overlap are judged on the ink. Local units (SVG:
  // before the CTM); undefined when the font gives no metrics (the font box stands in).
  const inkMemo = new Map();
  const glyphInk = (cs, ch, x, top, h) => {
    try {
      const font = `${cs.fontStyle} ${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
      const key = `${font}|${ch}`;
      let m = inkMemo.get(key);
      if (m === undefined) {
        inkCtx.font = font;
        const t = inkCtx.measureText(ch);
        m = t.fontBoundingBoxAscent > 0 && t.actualBoundingBoxAscent !== undefined ? {
          fa: t.fontBoundingBoxAscent, fd: t.fontBoundingBoxDescent, l: t.actualBoundingBoxLeft,
          r: t.actualBoundingBoxRight, a: t.actualBoundingBoxAscent, d: t.actualBoundingBoxDescent} : null;
        inkMemo.set(key, m);
      }
      if (!m || !(m.r + m.l > 0) || !(m.a + m.d > 0)) return undefined;
      const k = h / (m.fa + m.fd);
      const base = top + m.fa * k;
      return [x - m.l * k, base - m.a * k, x + m.r * k, base + m.d * k];
    } catch (e) {
      return undefined;
    }
  };
  const XS = [0.25, 0.45, 0.65];
  const YS = [0.36, 0.56, 0.74];
  // balance: the picture's paint as ink mass on a grid of CELL px cells (frame pixels x alpha), for geometry_qc's
  // balance check. Not counted: the frame's chrome, the captions, a world's dressing and terrain, a ground's paper,
  // and any box that covers most of the frame (a backdrop, a texture, a vignette): the ground, not the content.
  const CELL = 40;
  const GW = Math.ceil(W / CELL);
  const GH = Math.ceil(H / CELL);
  const mass = new Float64Array(GW * GH);
  const BAL_SKIP = new Set(['chrome', 'caption', 'dressing', 'terrain', 'paper']);
  const balSkip = (el) => BAL_SKIP.has(roleOf(el));
  // only the paint ON SCREEN weighs: a box partly off the frame adds its mass times the share of it that is in frame.
  // Was: the whole mass spread over the in-frame part, so a long beam path mostly above the frame (ep02 u062, the
  // S6 prime cut-in) piled its full weight into the top rows and the picture read 28% top-heavy
  const addMass = (x0, y0, x1, y1, w) => {
    const full = (x1 - x0) * (y1 - y0);
    x0 = Math.max(0, x0); y0 = Math.max(0, y0); x1 = Math.min(W, x1); y1 = Math.min(H, y1);
    const area = (x1 - x0) * (y1 - y0);
    if (!(w > 0) || !(area > 0)) return;
    if (full > area) w *= area / full;
    for (let j = Math.floor(y0 / CELL); j < Math.min(GH, Math.ceil(y1 / CELL)); j++) {
      const oy = Math.min(y1, (j + 1) * CELL) - Math.max(y0, j * CELL);
      for (let i = Math.floor(x0 / CELL); i < Math.min(GW, Math.ceil(x1 / CELL)); i++) {
        const ox = Math.min(x1, (i + 1) * CELL) - Math.max(x0, i * CELL);
        if (ox > 0 && oy > 0) mass[j * GW + i] += (w * ox * oy) / area;
      }
    }
  };
  const TEXT_FILL = 0.45; // share of a glyph's ink box its strokes cover
  // a line (a stroked path, a rule: at most LINE_PX thick) weighs LINE_WEIGHT of its ink against filled shapes and
  // words: a beam, a chain or a hairline rule draws the eye less than a block of type or a panel of the same ink
  const LINE_PX = 8;
  const LINE_WEIGHT = 0.5;
  // paint weighs by its contrast with the ground (a dark panel on the vault's dark ground is barely there; white type
  // on it is all there): relative luminance of a CSS colour (the first colour of a gradient), undefined if none
  const lumOf = (c) => {
    const m = c && c.match(/rgba?\(([^)]+)\)/);
    if (!m) return undefined;
    const [r, g, bl] = m[1].split(/[ ,/]+/).filter(Boolean).slice(0, 3).map((v) => {
      const x = Number(v) / 255;
      return x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * r + 0.7152 * g + 0.0722 * bl;
  };
  let groundL = 0.5;  // the topmost frame-sized box with a solid or gradient background is the ground
  for (const e of [document.documentElement, document.body, ...document.body.querySelectorAll('*')]) {
    const b = e.getBoundingClientRect();
    if (b.width < 0.9 * W || b.height < 0.9 * H || opacityOf(e) < 0.5) continue;
    const cs = getComputedStyle(e);
    const l = alphaOf(cs.backgroundColor) > 0.9 ? lumOf(cs.backgroundColor)
      : /gradient/.test(cs.backgroundImage) ? lumOf(cs.backgroundImage)
        : e instanceof SVGElement && alphaOf(cs.fill) > 0.9 && /^(rect|path)$/.test(e.tagName) ? lumOf(cs.fill) : undefined;
    if (l !== undefined) groundL = l;
  }
  const contrast = (c) => {
    const l = lumOf(c);
    return l === undefined ? 0.5 : Math.min(1, Math.max(0.05, 2 * Math.abs(l - groundL)));
  };
  const heavy = []; // the heaviest marks, to say what a picture leans on
  const slivers = [];
  const SLIVER_ON = 0.3;   // at most this share of the mark's box in frame
  const SLIVER_W = 150;    // ... and visibly painted (balance mass on screen)
  const SLIVER_PX = 900;   // ... over at least this much frame
  const note = (e, x0, y0, x1, y1, w) => {
    if (heavy.length < 40 || w > heavy[heavy.length - 1].w) {
      heavy.push({name: nameOf(e), box: [r1(x0), r1(y0), r1(x1), r1(y1)], w: Math.round(w)});
      heavy.sort((p, q) => q.w - p.w);
      heavy.splice(40);
    }
  };

  owners.forEach((o, ti) => {
    const {el} = o;
    const glyphs = []; // [x0,y0,x1,y1,char, samples[[x,y]]]
    if (o.svg) {
      let n = 0;
      try { n = el.getNumberOfChars(); } catch (e) { n = 0; }
      const m = el.getScreenCTM();
      if (!m || !n) return;
      let raw = el.textContent || '';
      if (raw.length !== n) raw = raw.replace(/\s+/g, ' ');
      if (raw.length !== n) raw = raw.trim();
      const map = (x, y) => [m.a * x + m.c * y + m.e, m.b * x + m.d * y + m.f];
      for (let i = 0; i < Math.min(n, 300); i++) {
        let b;
        try { b = el.getExtentOfChar(i); } catch (e) { continue; }
        const ch = n === raw.length ? raw[i] : '?';
        if (b.width < 0.5 || /\s/.test(ch)) continue;
        const cs = [map(b.x, b.y), map(b.x + b.width, b.y), map(b.x, b.y + b.height), map(b.x + b.width, b.y + b.height)];
        const xs = cs.map((c) => c[0]);
        const ys = cs.map((c) => c[1]);
        // a glyph set along a path (a stamp's ring) is turned: its extent box bounds the turned glyph and the ink
        // measure (upright, on a baseline) would put the samples beside it, so the box stands in
        let turned = 0;
        try { turned = Math.abs(el.getRotationOfChar(i)) % 360; } catch (e) { turned = 0; }
        const upright = turned < 2 || turned > 358;
        const li = (upright ? glyphInk(o.cs, ch, b.x, b.y, b.height) : undefined) ?? [b.x, b.y, b.x + b.width, b.y + b.height];
        const ic = [map(li[0], li[1]), map(li[2], li[1]), map(li[0], li[3]), map(li[2], li[3])];
        const ink = [Math.min(...ic.map((c) => c[0])), Math.min(...ic.map((c) => c[1])), Math.max(...ic.map((c) => c[0])),
          Math.max(...ic.map((c) => c[1]))];
        const samples = [];
        for (const fy of YS) for (const fx of XS) samples.push(map(li[0] + fx * (li[2] - li[0]), li[1] + fy * (li[3] - li[1])));
        glyphs.push([Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys), ch, samples, ink]);
      }
    } else {
      const raw = o.node.textContent || '';
      const rg = document.createRange();
      for (let i = 0; i < Math.min(raw.length, 300); i++) {
        const ch = raw[i];
        if (/\s/.test(ch)) continue;
        rg.setStart(o.node, i);
        rg.setEnd(o.node, i + 1);
        const b = rg.getBoundingClientRect();
        if (b.width < 0.5 || b.height < 0.5) continue;
        const ink = glyphInk(o.cs, ch, b.left, b.top, b.height) ?? [b.left, b.top, b.right, b.bottom];
        const samples = [];
        for (const fy of YS) for (const fx of XS) samples.push([ink[0] + fx * (ink[2] - ink[0]), ink[1] + fy * (ink[3] - ink[1])]);
        glyphs.push([b.left, b.top, b.right, b.bottom, ch, samples, ink]);
      }
    }
    if (!glyphs.length) return;
    const box = [Math.min(...glyphs.map((g) => g[0])), Math.min(...glyphs.map((g) => g[1])),
      Math.max(...glyphs.map((g) => g[2])), Math.max(...glyphs.map((g) => g[3]))];
    const ink = [Math.min(...glyphs.map((g) => g[6][0])), Math.min(...glyphs.map((g) => g[6][1])),
      Math.max(...glyphs.map((g) => g[6][2])), Math.max(...glyphs.map((g) => g[6][3]))];
    if (box[2] < 0 || box[3] < 0 || box[0] > W || box[1] > H) return; // wholly off the frame: not on screen at all
    const own = o.svg ? el : el;
    const id = texts.length;
    const offframe = [];
    const clipped = [];
    const over = new Map(); // occluder idx -> glyph indices (painted over the glyph)
    const back = new Map(); // backing idx (-1: nothing) -> glyph indices (what the glyph sits on)
    glyphs.forEach((g, gi) => {
      const gk = g[6];
      if (gk[0] < -2 || gk[1] < -2 || gk[2] > W + 2 || gk[3] > H + 2) offframe.push(gi);
      let missing = 0;
      let inside = 0;
      for (const [sx, sy] of g[5]) {
        if (sx < 0 || sy < 0 || sx >= W || sy >= H) continue;
        inside++;
        const stack = document.elementsFromPoint(sx, sy);
        const k = stack.findIndex((e) => e === own || own.contains(e));
        if (k < 0) { missing++; continue; }
        for (let j = 0; j < k; j++) {
          const e = stack[j];
          if (e.contains(own)) continue;
          const p = paintOf(e, sx, sy);
          if (p.a < 0.3) continue;
          const oi = occOf(e, p);
          if (!over.has(oi)) over.set(oi, new Set());
          over.get(oi).add(gi);
        }
        // what the glyph is painted on: the first thing below it that paints (its own HTML box counts)
        let bk = -1;
        if (!o.svg) {
          const p = paintOf(stack[k], sx, sy);
          if (p.kind === 'box' && p.a >= 0.3) bk = occOf(stack[k], p);
        }
        for (let j = k + 1; bk < 0 && j < stack.length; j++) {
          const e = stack[j];
          if (own.contains(e)) continue;
          const p = paintOf(e, sx, sy);
          if (p.a < 0.3) continue;
          // the text's own paragraph: a highlight span that wraps sits in its parent's line boxes (whose tall rects,
          // line-height included, reach the next line), so the parent's text is not something it is drawn over
          if (p.kind === 'text' && e.contains(own)) continue;
          bk = occOf(e, p);
        }
        if (!back.has(bk)) back.set(bk, new Map());
        back.get(bk).set(gi, (back.get(bk).get(gi) ?? 0) + 1);
      }
      if (inside && missing >= Math.max(2, Math.ceil(inside / 3))) clipped.push(gi);
    });
    const chars = (ix) => ix.map((i) => glyphs[i][4]).join('');
    let overflow;
    if (!o.svg) {
      // an ancestor (up to 3 levels) with hidden overflow whose content is wider/taller than its box
      let a = el;
      for (let d = 0; a && d < 4; d++, a = a.parentElement) {
        const cs = getComputedStyle(a);
        if (/(hidden|clip)/.test(cs.overflow + cs.overflowX + cs.overflowY) &&
          (a.scrollWidth > a.clientWidth + 2 || a.scrollHeight > a.clientHeight + 2)) {
          overflow = {ellipsis: cs.textOverflow === 'ellipsis', sw: a.scrollWidth, cw: a.clientWidth, sh: a.scrollHeight, ch: a.clientHeight};
          break;
        }
      }
    }
    texts.push({id, text: o.text.slice(0, 160), role: roleOf(el), name: nameOf(el), svg: o.svg, grp: grpOf(el),
      ground: el.closest('[data-ground]') ? true : undefined,
      marquee: el.closest('[data-marquee]') ? true : undefined,
      hidden: glyphs.every((_, gi) => clipped.includes(gi) || offframe.includes(gi)) ? true : undefined,
      vbox: clipped.length || offframe.length ? (() => {
        const drawn = glyphs.filter((_, gi) => !clipped.includes(gi) && !offframe.includes(gi));
        return drawn.length ? [r1(Math.min(...drawn.map((q) => q[6][0]))), r1(Math.min(...drawn.map((q) => q[6][1]))),
          r1(Math.max(...drawn.map((q) => q[6][2]))), r1(Math.max(...drawn.map((q) => q[6][3])))] : undefined;
      })() : undefined,
      px: r1(parseFloat(o.cs.fontSize) * scaleOf(el)), opacity: Math.round(o.op * 100) / 100,
      box: box.map(r1), ink: ink.map(r1), n: glyphs.length, g: glyphs.map((q) => q[4]).join(''),
      offframe: offframe.length ? chars(offframe) : undefined,
      offframe_n: offframe.length || undefined,
      clipped: clipped.length ? chars(clipped) : undefined,
      clipped_n: clipped.length || undefined,
      overflow});
    if (!balSkip(el)) {
      const c = contrast(o.svg ? o.cs.fill : o.cs.color);
      let tw = 0;
      glyphs.forEach((g, gi) => {
        if (clipped.includes(gi)) return;
        const k = g[6];
        const w = o.op * c * TEXT_FILL * (k[2] - k[0]) * (k[3] - k[1]);
        tw += w;
        addMass(k[0], k[1], k[2], k[3], w);
      });
      note(el, ink[0], ink[1], ink[2], ink[3], tw);
    }
    for (const [oi, gs] of over) {
      const ix = [...gs].sort((a, b) => a - b);
      hits.push({text: id, by: oi, glyphs: ix.length, chars: chars(ix), first: ix[0], idx: ix});
    }
    for (const [bi, gs] of back) {
      const ix = [...gs.keys()].sort((a, b) => a - b);
      // strong: glyphs with >= 2 of their samples on it (one sample can graze a plate's edge)
      const strong = ix.filter((i) => gs.get(i) >= 2);
      backs.push({text: id, on: bi, glyphs: ix.length, chars: chars(ix), first: ix[0], idx: ix, strong});
    }
  });
  // one point's mass, in its cell, if it is on screen (returns what it added)
  const addPoint = (x, y, w) => {
    if (!(w > 0) || x < 0 || y < 0 || x >= W || y >= H) return 0;
    mass[Math.floor(y / CELL) * GW + Math.floor(x / CELL)] += w;
    return w;
  };
  const FILL_N = 16;      // a shape's fill is sampled at FILL_N x FILL_N points of its box
  const STROKE_N = 48;    // its stroke at STROKE_N points along its path
  // an SVG shape's on-screen mass from samples; null when it can't be sampled (no geometry API: weighed by its box)
  const shapeMass = (e, v, cs) => {
    if (typeof e.getBBox !== 'function' || typeof e.getScreenCTM !== 'function') return null;
    let bb; let m;
    try { bb = e.getBBox(); m = e.getScreenCTM(); } catch (err) { return null; }
    if (!m || !bb) return null;
    const at = (x, y) => [m.a * x + m.c * y + m.e, m.b * x + m.d * y + m.f];
    const pts = [];   // collected first: a shape that fails part way is weighed by its box, never twice
    const fw = v.op * v.fa * contrast(cs.fill);
    if (fw > 0 && bb.width > 0 && bb.height > 0) {
      if (typeof e.isPointInFill !== 'function') return null;
      const cellA = Math.abs(m.a * m.d - m.b * m.c) * (bb.width / FILL_N) * (bb.height / FILL_N);
      for (let j = 0; j < FILL_N; j++) {
        for (let i = 0; i < FILL_N; i++) {
          const x = bb.x + ((i + 0.5) * bb.width) / FILL_N;
          const y = bb.y + ((j + 0.5) * bb.height) / FILL_N;
          let inside = false;
          try { inside = e.isPointInFill(new DOMPoint(x, y)); } catch (err) { return null; }
          if (inside) {
            const [sx, sy] = at(x, y);
            pts.push([sx, sy, fw * cellA]);
          }
        }
      }
    }
    if (v.sa > 0 && v.sw > 0) {
      if (typeof e.getTotalLength !== 'function' || typeof e.getPointAtLength !== 'function') return null;
      let len;
      try { len = e.getTotalLength(); } catch (err) { return null; }
      const each = (v.op * v.sa * contrast(cs.stroke) * v.sw * (v.sw <= LINE_PX ? LINE_WEIGHT : 1) * len * scaleOf(e)) / STROKE_N;
      for (let i = 0; i < STROKE_N; i++) {
        let q;
        try { q = e.getPointAtLength(((i + 0.5) * len) / STROKE_N); } catch (err) { return null; }
        const [sx, sy] = at(q.x, q.y);
        pts.push([sx, sy, each]);
      }
    }
    return pts.reduce((t, [x, y, pw]) => t + addPoint(x, y, pw), 0);
  };
  // the rest of the paint: SVG shapes (a fill by its box, a stroke by its length x width), media, HTML boxes with a
  // background. Text is counted glyph by glyph above.
  for (const e of document.body.querySelectorAll('*')) {
    if (balSkip(e)) continue;
    const v = staticOf(e);
    if (v.kind === 'text' || !(v.a > 0 || v.svgShape)) continue;
    // a stroked shape's box with its stroke: a straight horizontal or vertical line has a zero-height (or -width)
    // geometry box, and was skipped as empty (a rule, a track, a beam at rest weighed nothing)
    const r0 = e.getBoundingClientRect();
    const pad = v.svgShape && v.sa > 0 ? v.sw / 2 : 0;
    const b = pad ? {left: r0.left - pad, top: r0.top - pad, right: r0.right + pad, bottom: r0.bottom + pad,
      width: r0.width + 2 * pad, height: r0.height + 2 * pad} : r0;
    const cw = Math.min(W, b.right) - Math.max(0, b.left);
    const ch = Math.min(H, b.bottom) - Math.max(0, b.top);
    if (cw <= 0 || ch <= 0 || cw * ch > 0.6 * W * H) continue;
    // a surface the picture lies on (a macro insert's ticket or sheet: past two or more frame edges, a quarter of
    // the frame) is the ground, not content: its mass made every ticket read as top-heavy
    const past = (b.left < -2) + (b.top < -2) + (b.right > W + 2) + (b.bottom > H + 2);
    if (past >= 2 && cw * ch > 0.25 * W * H) continue;
    let w = 0;
    const cs = getComputedStyle(e);
    const onScreen = b.width * b.height > 0 ? (cw * ch) / (b.width * b.height) : 1;
    const sampled = v.svgShape ? shapeMass(e, v, cs) : null;
    if (sampled !== null) {
      // a shape is weighed where its paint is: its fill sampled inside the shape, its stroke along its path, each
      // sample counted only on screen. Was: the fill as the bounding box's area and the stroke spread over that box,
      // so the scale's beam and pans (one path, its box from pan to pan and 140px above the frame) weighed like a
      // filled slab across the top rows (ep02 u062)
      w = sampled;
    } else {
      if (v.svgShape) {
        w = v.op * v.fa * contrast(cs.fill) * b.width * b.height;
        if (v.sa > 0 && v.sw > 0) w += v.op * v.sa * contrast(cs.stroke) * v.sw * 2 * (b.width + b.height) * (v.sw <= LINE_PX ? LINE_WEIGHT : 1);
        w = Math.min(w, b.width * b.height * v.op);
      } else if (v.html) {
        w = v.a * contrast(alphaOf(cs.backgroundColor) > 0 ? cs.backgroundColor : cs.backgroundImage) * b.width * b.height
          * (Math.min(b.width, b.height) <= LINE_PX ? LINE_WEIGHT : 1);
      } else {
        w = v.a * 0.5 * b.width * b.height;   // a picture: its contrast is unknown
      }
      addMass(b.left, b.top, b.right, b.bottom, w);
      w *= onScreen;   // as addMass weighs it
    }
    if (w >= 1) note(e, b.left, b.top, b.right, b.bottom, w);
    // a sliver: a mark mostly past a frame edge with a scrap of it showing (a punch-in cropping a beam, a panel's
    // corner): the eye reads a fragment, not a crop (ep02 u062, u084, u108). geometry_qc's edge_sliver judges these.
    // a map's routes and coasts run off the frame by design, and so does a mark declared data-qc="bleed"
    // drawn marks only: an HTML box parked past the edge (a photo prop's panel, 7px of the ground's own tone at the
    // right edge of ep01 u017) is layout, not a fragment the eye reads
    // ... and not a hairline (a map's graticule or a compass tick at 1.2px running off the frame: ep02 u002, u040)
    if (past && v.svgShape && ((v.fa > 0 && e.tagName.toLowerCase() !== 'line') || v.sw > 2) && onScreen < SLIVER_ON && w >= SLIVER_W && cw * ch >= SLIVER_PX && !e.closest('[data-map]') && roleOf(e) !== 'bleed') {
      slivers.push({name: nameOf(e), box: [r1(b.left), r1(b.top), r1(b.right), r1(b.bottom)], on: r1(onScreen * 100) / 100,
        w: Math.round(w)});
    }
  }
  const balance = {cell: CELL, w: GW, h: GH, m: [], intent: [...new Set([...document.querySelectorAll('[data-balance]')]
    .map((e) => e.getAttribute('data-balance')))], heavy: heavy.slice(0, 8), ground: r1(groundL * 100) / 100,
    slivers: slivers.sort((p, q) => q.w - p.w).slice(0, 8)};
  mass.forEach((v, i) => { if (v >= 1) balance.m.push([i, Math.round(v)]); });

  // the paper a ground lays its component on (the Desk's page publishes it as a [data-qc="paper"] box) and what of
  // the component's paint leaves it: graphic content off its paper, onto the folder or the wood
  const paper = [...document.querySelectorAll('[data-qc="paper"]')].map((e) => {
    const b = e.getBoundingClientRect();
    return [r1(b.left), r1(b.top), r1(b.right), r1(b.bottom)];
  });
  const spill = [];
  if (paper.length) {
    const [px0, py0, px1] = paper[0];
    for (const layer of document.querySelectorAll('[data-ground="content"]')) {
      for (const e of layer.querySelectorAll('*')) {
        const v = staticOf(e);
        let a = 0;
        if (v.svgShape) a = v.op * Math.max(v.fa, v.sa);
        else if (v.html) a = v.a; // its text is judged glyph by glyph (texts[].ground)
        else a = v.a || 0;
        if (a < 0.3 || v.kind === 'text') continue;
        const b = e.getBoundingClientRect();
        // on the frame only (off the frame is text_off_frame's); a backdrop the size of the frame is not content
        const x0 = Math.max(0, b.left);
        const y0 = Math.max(0, b.top);
        const x1 = Math.min(W, b.right);
        const y1 = Math.min(H, b.bottom);
        if (x1 - x0 < 1 || y1 - y0 < 1 || (x1 - x0) * (y1 - y0) > 0.6 * W * H) continue;
        const out = Math.max(px0 - x0, x1 - px1, py0 - y0); // the paper runs off the frame's foot
        if (out > 2) spill.push({name: nameOf(e), kind: v.svgShape ? 'shape' : v.html ? 'box' : 'media',
          box: [r1(x0), r1(y0), r1(x1), r1(y1)], out: r1(out)});
      }
    }
    spill.sort((p, q) => q.out - p.out);
    spill.splice(20);
  }
  // maps: the frame's span (km) and the marked places on screen (the map's own markers, and a lens's)
  const maps = [...document.querySelectorAll('[data-map]')].map((e) => {
    let m = {};
    try { m = JSON.parse(e.getAttribute('data-map') || '{}'); } catch (err) { m = {}; }
    const places = [...e.querySelectorAll('[data-place]')].filter((p) => opacityOf(p) > 0.3).map((p) => {
      const b = p.getBoundingClientRect();
      return {kind: p.getAttribute('data-place'), c: [r1((b.left + b.right) / 2), r1((b.top + b.bottom) / 2)]};
    });
    return {...m, places};
  });
  style.remove();
  // labelled parts ([data-part]) and the callouts / cards drawn over them ([data-callout]): how much of each part's box a
  // callout painted after it covers (a callout of the part itself, data-callout = its id, is the part's own: the
  // gauge on the reservoir). A part covered partly reads as cut ("2¢" under the $7.8B callout); wholly is hidden.
  const parts = [];
  const callouts = [...document.querySelectorAll('[data-callout]')].filter((e) => opacityOf(e) >= 0.3);
  const all = [...document.querySelectorAll('*')];
  const order = new Map(all.map((e, i) => [e, i]));
  for (const p of document.querySelectorAll('[data-part]')) {
    if (opacityOf(p) < 0.3) continue;
    const b = p.getBoundingClientRect();
    const area = Math.max(1, b.width * b.height);
    if (b.right <= 0 || b.bottom <= 0 || b.left >= W || b.top >= H || area < 4) continue;
    let worst = null;
    for (const c of callouts) {
      if (c === p || c.contains(p) || p.contains(c) || order.get(c) < order.get(p)) continue;
      if (c.getAttribute('data-callout') === p.getAttribute('data-part')) continue;
      const q = c.getBoundingClientRect();
      const w = Math.min(b.right, q.right) - Math.max(b.left, q.left);
      const h = Math.min(b.bottom, q.bottom) - Math.max(b.top, q.top);
      if (w <= 0 || h <= 0) continue;
      const cov = (w * h) / area;
      if (!worst || cov > worst.cov) worst = {cov: Math.round(cov * 1000) / 1000, by: c.getAttribute('data-callout') || nameOf(c),
        cbox: [r1(q.left), r1(q.top), r1(q.right), r1(q.bottom)]};
    }
    // lit: the part is the scene's accent (data-accent="1" on it, inside it or around it): diagram_geometry's lit_cut
    const lit = Boolean(p.closest('[data-accent="1"]') || p.querySelector('[data-accent="1"]'));
    parts.push({part: p.getAttribute('data-part'), box: [r1(b.left), r1(b.top), r1(b.right), r1(b.bottom)], ...(lit ? {lit} : {}),
      ...(worst ? {covered: worst} : {})});
  }
  // lines: each [data-qc="line"] (a pipe, a wire) drawn, from its data-from part to its data-to part, as LINE_N screen
  // points along its first path and its half width (diagram_geometry.probe_scene: line_from_off, orphaned ends)
  const LINE_N = 8;
  const lines = [];
  for (const e of document.querySelectorAll('[data-qc="line"]')) {
    if (opacityOf(e) < 0.3) continue;
    const path = e.querySelector('path, line, polyline');
    if (!path || typeof path.getTotalLength !== 'function') continue;
    let len;
    let m;
    try { len = path.getTotalLength(); m = path.getScreenCTM(); } catch (err) { continue; }
    if (!(len > 0) || !m) continue;
    const pts = [];
    for (let i = 0; i < LINE_N; i++) {
      const q = path.getPointAtLength((i * len) / (LINE_N - 1));
      const s2 = new DOMPoint(q.x, q.y).matrixTransform(m);
      pts.push([r1(s2.x), r1(s2.y)]);
    }
    const sw = parseFloat(getComputedStyle(path).strokeWidth) || 0;
    lines.push({from: e.getAttribute('data-from') ?? '', to: e.getAttribute('data-to') ?? '', pts,
      half: r1((sw * Math.hypot(m.a, m.b)) / 2)});
  }
  return {texts, occluders, hits, backs, paper, spill, maps, parts, lines, balance};
}

/**
 * Wrap a Remotion browser (openBrowser) so every page renderStill opens runs `pageGeometry` just before it closes.
 * Returns a handle: set `want = true` before a renderStill, read `take()` after it.
 */
export function hookGeometry(browser, width, height) {
  const state = {want: false, last: null, error: null};
  const orig = browser.newPage.bind(browser);
  browser.newPage = async (...args) => {
    const page = await orig(...args);
    const close = page.close.bind(page);
    page.close = async (...cargs) => {
      if (state.want) {
        try {
          state.last = await page.evaluate(pageGeometry, width, height);
        } catch (e) {
          state.error = String(e?.message ?? e).slice(0, 300);
        }
      }
      return close(...cargs);
    };
    return page;
  };
  state.take = () => {
    const out = {geometry: state.last, error: state.error};
    state.last = null;
    state.error = null;
    return out;
  };
  return state;
}
