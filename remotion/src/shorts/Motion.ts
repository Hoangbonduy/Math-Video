export function ease(frame:number, start:number, end:number) {
  const t = Math.max(0, Math.min(1, (frame-start)/Math.max(1,end-start)));
  return t*t*(3-2*t);
}
export function reaction(frame:number, cue:number) {
  return {gaze:ease(frame,cue,cue+4), turn:ease(frame,cue+3,cue+14),
    shoulders:ease(frame,cue+8,cue+22), lift:ease(frame,cue+12,cue+24)};
}
