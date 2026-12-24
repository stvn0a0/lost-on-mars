// Draws the map, the two paths, and the photo lying on the ground.
import type { Meta, Step } from './core.ts';

export const COLORS = { log: '#ff7d66', photos: '#6fe0b8', real: '#ffffff', ground: '#e2b48c' };
const FLAT_M = 36;  // width of the flattened photo on the ground
interface Spot { x: number; y: number }

export class MapView {
  private g: CanvasRenderingContext2D;
  private meta: Meta | null = null;
  private map: ImageBitmap | null = null;
  private patch = document.createElement('canvas');
  private view = { x: 0, y: 0, across: 120 };  // center in map pixels, and meters across the short side
  private from = { ...this.view };
  private to = { ...this.view };
  private moved = 0;
  private frame = 0;
  private rows: Step[] = [];
  private pushes: number[] = [];
  still = false;  // for people who asked for less motion

  constructor(private canvas: HTMLCanvasElement) {
    this.g = canvas.getContext('2d')!;
    this.patch.width = this.patch.height = 0;
    new ResizeObserver(() => this.draw()).observe(canvas);
  }

  open(meta: Meta | null, map: ImageBitmap | null) {
    this.map?.close();
    this.meta = meta; this.map = map; this.rows = []; this.pushes = []; this.patch.width = 0;
    if (meta) this.view = this.from = this.to = { x: meta.origin[0], y: meta.origin[1], across: 120 };
    this.draw();
  }

  show(rows: Step[], pushes: number[], flat: ImageData | null) {
    this.rows = rows; this.pushes = pushes;
    if (flat) { this.patch.width = flat.width; this.patch.height = flat.height; this.patch.getContext('2d')!.putImageData(flat, 0, 0); }
    else this.patch.width = 0;
    const now = this.now();
    if (now) {
      const a = this.px(now.log), b = this.px(now.photos), apart = Math.hypot(now.log.x - now.photos.x, now.log.y - now.photos.y);
      this.from = { ...this.view };
      this.to = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, across: Math.max(110, apart * 1.9 + 40, Math.min(now.spread, 90) * 3.4) };
      this.moved = performance.now();
      if (this.still) this.view = { ...this.to };
    }
    this.draw();
  }

  private now() {
    const i = this.rows.length - 1;
    if (!this.meta || i < 0) return null;
    const p = this.meta.photos[i], r = this.rows[i];
    return { log: { x: p.logE, y: p.logN }, photos: { x: r.e, y: r.n }, real: { x: p.trueE, y: p.trueN }, spread: r.spread, answer: r.answer };
  }
  /** Meters east and north to map pixels. */
  private px(m: Spot): Spot {
    const { origin, sx, sy } = this.meta!;
    return { x: origin[0] + m.x / sx, y: origin[1] - m.y / sy };
  }

  private glide() {
    const t = Math.min(1, (performance.now() - this.moved) / 380), k = 1 - (1 - t) ** 2;
    for (const f of ['x', 'y', 'across'] as const) this.view[f] = this.from[f] + (this.to[f] - this.from[f]) * k;
    return t < 1;
  }

  draw() {
    if (this.frame) return;
    this.frame = requestAnimationFrame(() => {
      this.frame = 0;
      const more = !this.still && this.rows.length > 0 && this.glide();
      this.paint();
      if (more) this.draw();
    });
  }

  private paint() {
    const { g, canvas, meta, map } = this, w = canvas.clientWidth, h = canvas.clientHeight, dpr = Math.min(devicePixelRatio || 1, 2);
    if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) { canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr); }
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.fillStyle = '#2a2f38'; g.fillRect(0, 0, w, h);
    if (!meta || !map) return;
    const zoom = Math.min(w, h) * meta.sy / this.view.across;
    const at = (m: Spot): Spot => { const p = this.px(m); return { x: w / 2 + (p.x - this.view.x) * zoom, y: h / 2 + (p.y - this.view.y) * zoom }; };
    g.imageSmoothingQuality = 'high';
    g.drawImage(map, w / 2 - this.view.x * zoom, h / 2 - this.view.y * zoom, map.width * zoom, map.height * zoom);
    g.globalCompositeOperation = 'multiply'; g.fillStyle = COLORS.ground; g.fillRect(0, 0, w, h);
    g.globalCompositeOperation = 'color-dodge'; g.fillStyle = '#454545'; g.fillRect(0, 0, w, h); g.globalCompositeOperation = 'source-over';
    const now = this.now();
    if (!now) return;

    const here = at(now.photos), log = at(now.log), real = at(now.real), meter = zoom / meta.sy;
    if (this.patch.width) {
      const s = FLAT_M * meter;
      g.drawImage(this.patch, here.x - s / 2, here.y - s / 2, s, s);
    }
    const line = (points: Spot[], color: string, dash: number[], breaks: number[] = []) => {
      for (const [width, style] of [[5.5, 'rgba(24,26,32,.75)'], [2.5, color]] as const) {
        g.beginPath();
        points.forEach((p, i) => (i === 0 || breaks.includes(i) ? g.moveTo(p.x, p.y) : g.lineTo(p.x, p.y)));
        g.lineWidth = width; g.strokeStyle = style; g.lineJoin = 'round'; g.lineCap = 'round'; g.setLineDash(dash); g.stroke();
      }
      g.setLineDash([]);
    };
    line(this.meta!.photos.slice(0, this.rows.length).map(p => at({ x: p.logE, y: p.logN })), COLORS.log, [1, 7]);
    line(this.rows.map(r => at({ x: r.e, y: r.n })), COLORS.photos, [], this.pushes);

    // Where it could be, as far as the program knows
    g.beginPath(); g.arc(here.x, here.y, Math.max(now.spread * 2 * meter, 9), 0, 7);
    g.fillStyle = 'rgba(111,224,184,.13)'; g.fill(); g.lineWidth = 2; g.strokeStyle = COLORS.photos; g.stroke();
    const dot = (p: Spot, color: string) => { g.beginPath(); g.arc(p.x, p.y, 6, 0, 7); g.fillStyle = color; g.fill(); g.lineWidth = 2; g.strokeStyle = '#1b1e25'; g.stroke(); };
    dot(log, COLORS.log); dot(here, COLORS.photos);
    for (const [width, style] of [[5, '#1b1e25'], [2, COLORS.real]] as const) {
      g.beginPath(); g.moveTo(real.x - 7, real.y - 7); g.lineTo(real.x + 7, real.y + 7); g.moveTo(real.x + 7, real.y - 7); g.lineTo(real.x - 7, real.y + 7);
      g.lineWidth = width; g.strokeStyle = style; g.stroke();
    }

    // Labels sit on the outer side of each dot, so they point away from each other
    const right = here.x >= log.x;
    this.label('Where its photos put it', here, COLORS.photos, right, -20, w);
    this.label('Where it thought it was', log, COLORS.log, !right, 20, w);
    const bar = [10, 20, 50, 100].find(m => m * meter > 60) ?? 100;
    g.fillStyle = '#fff'; g.fillRect(16, h - 20, bar * meter, 3);
    g.font = '600 13px Overpass Variable, sans-serif'; g.textAlign = 'left'; this.outlined(`${bar} m`, 16, h - 28, '#fff');
  }

  private outlined(text: string, x: number, y: number, color: string) {
    const g = this.g;
    g.lineWidth = 4; g.lineJoin = 'round'; g.strokeStyle = 'rgba(24,26,32,.85)'; g.strokeText(text, x, y); g.fillStyle = color; g.fillText(text, x, y);
  }
  private label(text: string, p: Spot, color: string, right: boolean, dy: number, w: number) {
    const g = this.g;
    g.font = '650 15px Overpass Variable, sans-serif'; g.textAlign = 'left';
    const wide = g.measureText(text).width, x = right ? p.x + 14 : p.x - 14 - wide;
    this.outlined(text, Math.max(10, Math.min(w - wide - 10, x)), p.y + dy + 5, color);
  }
}
