// What the player knows between two photos. No drawing and no clock in here, so it can be tested.
import type { Step } from './core.ts';

export const SLOW_MS = 1000, SLOW_IN_A_ROW = 5, NORMAL_SEARCH_M = 60;
export type Mode = 'live' | 'saved';

export class Player {
  run = 0;
  next = 0;
  photos = 0;
  mode: Mode = 'live';
  playing = true;
  photosOn = true;
  waiting = false;  // one photo is being worked on
  rows: Step[] = [];
  pushedAt: number[] = [];
  private slow = 0;

  /** A new flight or a restart. Answers from before this belong to an old run. */
  begin(photos: number): number {
    this.run++;
    this.next = 0; this.photos = photos; this.photosOn = true; this.waiting = false;
    this.rows = []; this.pushedAt = []; this.slow = 0;
    return this.run;
  }

  /** Which photo to work on now, or null. Never two at once. */
  ask(): number | null {
    if (!this.playing || this.waiting || this.next >= this.photos) return null;
    this.waiting = true;
    return this.next;
  }

  /** False when the answer is old news. */
  answer(run: number, photo: number, row: Step, ms: number): boolean {
    if (run !== this.run || photo !== this.next) return false;
    this.waiting = false;
    this.rows.push(row);
    this.next++;
    // Searching wide is slow everywhere, so only normal photos say whether the device keeps up.
    if (this.mode === 'live' && row.p !== null && row.half <= NORMAL_SEARCH_M) this.slow = ms > SLOW_MS ? this.slow + 1 : 0;
    return true;
  }

  get tooSlow(): boolean { return this.mode === 'live' && this.slow >= SLOW_IN_A_ROW; }
  /** The first photo a push can still change: not the one being worked on, but the one after it. */
  private get upcoming(): number { return this.next + (this.waiting ? 1 : 0); }
  get canSteer(): boolean { return this.mode === 'live' && this.upcoming < this.photos; }
  get done(): boolean { return this.photos > 0 && this.next >= this.photos; }

  push(): boolean {
    if (!this.canSteer) return false;
    this.pushedAt.push(this.upcoming);
    return true;
  }
}

/** Saved rows are [e, n, spread, answer]; see pack.py. */
export function savedStep([e, n, spread, answer]: number[]): Step {
  return { e, n, spread, p: null, answer: (['NOT SURE', 'NO', 'YES'] as const)[answer], half: 0, weight: 0 };
}
