/** The empty page a chart moves into when it is opened in its own window. The
 *  Trade page fills it; on its own it holds nothing. */
export const dynamic = 'force-static';

export function GET() {
  return new Response('<!doctype html><html lang="en"><head><meta charset="utf-8"><title>EulerLab chart</title></head><body></body></html>', {
    headers: { 'content-type': 'text/html; charset=utf-8' },
  });
}
