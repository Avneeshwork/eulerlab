/**
 * Charts take turns to draw (ADR-242).
 *
 * Redrawing one chart costs a few milliseconds. Eight at once would miss the
 * 16 a smooth screen allows, so at most two draw in any one frame and the rest
 * wait for the next. With four charts each still moves 30 times a second, far
 * more often than a price does, and dragging and typing stay smooth.
 */

const A_FRAME = 2;

/** Draws once; true if it has more to do. */
type Job = () => boolean;
type Queue = { jobs: Set<Job>; frame: number };
/** One queue a window: a chart in its own window follows that screen's frames. */
const queues = new Map<Window, Queue>();

function run(view: Window, queue: Queue) {
  queue.frame = 0;
  for (const job of [...queue.jobs].slice(0, A_FRAME)) {
    queue.jobs.delete(job);
    if (job()) queue.jobs.add(job); // to the back
  }
  if (queue.jobs.size) queue.frame = view.requestAnimationFrame(() => run(view, queue));
  else queues.delete(view);
}

/** Draw soon. Asking again before the turn comes changes nothing. */
export function takeTurn(view: Window, job: Job) {
  let queue = queues.get(view);
  if (!queue) queues.set(view, (queue = { jobs: new Set(), frame: 0 }));
  queue.jobs.add(job);
  const { frame } = queue;
  if (!frame) queue.frame = view.requestAnimationFrame(() => run(view, queue));
}

export function leaveTurns(job: Job) {
  for (const { jobs } of queues.values()) jobs.delete(job);
}
