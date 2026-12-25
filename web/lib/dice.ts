/** The same numbers every time, so a drawing made with them does not change between visits. */
export function dice(seed: number): () => number {
  let n = seed;
  return () => {
    n = (n * 16807) % 2147483647;
    return n / 2147483647;
  };
}
