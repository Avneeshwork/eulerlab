/**
 * The film's screens must not import each other in a circle (ADR-297).
 *
 * On 2026-12-27 `head.ts` began to import from `scenery.ts`, which closed a circle through
 * `den`, `poses` and `body`. Every check passed (types, lint, these tests) and the first
 * film failed with "Cannot access 'GRIPS' before initialization", because only the browser
 * loads those files in that order. A circle among them is now a failed test.
 */

import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { test } from 'node:test';

type Graph = Map<string, string[]>;

/** Every circle in the graph, each as the chain of names that closes on itself. */
function circles(graph: Graph): string[] {
  const found = new Set<string>();
  const state = new Map<string, 1 | 2>();
  const stack: string[] = [];
  const visit = (node: string): void => {
    state.set(node, 1);
    stack.push(node);
    for (const next of graph.get(node) ?? []) {
      if (state.get(next) === 1) found.add([...stack.slice(stack.indexOf(next)), next].join(' -> '));
      else if (!state.has(next)) visit(next);
    }
    stack.pop();
    state.set(node, 2);
  };
  for (const node of graph.keys()) if (!state.has(node)) visit(node);
  return [...found];
}

const WEB = fileURLToPath(new URL('..', import.meta.url));

function resolve(from: string, spec: string): string | null {
  const base = spec.startsWith('.') ? path.resolve(path.dirname(from), spec) : spec.startsWith('@/') ? path.join(WEB, spec.slice(2)) : null;
  if (!base) return null;
  return [`${base}.ts`, `${base}.tsx`, path.join(base, 'index.ts')].find((file) => fs.existsSync(file)) ?? null;
}

/** The files `components/studio` loads when it starts, by their imports that are not only types. */
function studio(): Graph {
  const graph: Graph = new Map();
  const todo: string[] = [];
  const walk = (dir: string): void => {
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      const file = path.join(dir, entry.name);
      if (entry.isDirectory()) walk(file);
      else if (/\.tsx?$/.test(entry.name) && !entry.name.includes('.test.')) todo.push(file);
    }
  };
  walk(path.join(WEB, 'components/studio'));
  for (let file = todo.pop(); file; file = todo.pop()) {
    if (graph.has(file)) continue;
    const source = fs.readFileSync(file, 'utf8');
    const loads = [...source.matchAll(/^(?:import|export)\s+(?!type\b)[^;]*?from\s+'([^']+)'/gms), ...source.matchAll(/^import\s+'([^']+)'/gm)];
    const edges = [...new Set(loads.map((m) => resolve(file, m[1])).filter((f): f is string => f !== null))];
    graph.set(file, edges);
    todo.push(...edges);
  }
  return new Map([...graph].map(([file, edges]) => [path.relative(WEB, file), edges.map((e) => path.relative(WEB, e))]));
}

test('a circle is found, and a chain is not', () => {
  const chain: Graph = new Map([['a', ['b']], ['b', ['c']], ['c', []]]);
  assert.deepEqual(circles(chain), []);
  const loop: Graph = new Map([['a', ['b']], ['b', ['c']], ['c', ['a']]]);
  assert.deepEqual(circles(loop), ['a -> b -> c -> a']);
});

test('the screens that draw the film do not import each other in a circle', () => {
  const graph = studio();
  assert.ok(graph.size > 15, 'it read the studio files');
  assert.deepEqual(circles(graph), []);
});
