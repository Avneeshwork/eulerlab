/** Charts with the same link colour show the crosshair at the same moment. */

type Follower = { link: string | null; point: (key: number | null) => void };
const followers = new Set<Follower>();

export function joinCrosshair(follower: Follower): () => void {
  followers.add(follower);
  return () => {
    followers.delete(follower);
  };
}

/** `key` is the display time being pointed at; null when the cursor leaves. */
export function pointCrosshair(from: Follower, key: number | null) {
  if (!from.link) return;
  for (const other of followers) if (other !== from && other.link === from.link) other.point(key);
}
