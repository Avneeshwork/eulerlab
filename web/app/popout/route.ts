/** The empty page a chart moves into when it is opened in its own window. The
 *  Trade page fills it; on its own it holds nothing. */
export const dynamic = 'force-static';

export function GET() {
  return new Response('<!doctype html><html lang="en"><head><meta charset="utf-8"><title>EulerLab chart</title><link rel="icon" href="/icon.svg" type="image/svg+xml"></head><body></body></html>', {
    headers: { 'content-type': 'text/html; charset=utf-8' },
  });
}
