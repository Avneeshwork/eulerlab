/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // NEXT_DIST_DIR lets a production build run beside `next dev`, which owns .next.
  distDir: process.env.NEXT_DIST_DIR || '.next',
  // The proxy's default 30-second limit cut off the research library's AI
  // drafts (2026-10-17): a free model can take minutes, and the API may try
  // several. Ten minutes covers its worst case (`chat.complete_any`).
  experimental: { proxyTimeout: 600_000 },
  // The Python API runs on :8000. Proxying through Next means the browser only
  // ever talks to one origin, so there is no CORS surface and no API URL baked
  // into the client bundle.
  async rewrites() {
    // EULERLAB_API points a second UI at a second API (a review copy beside the running one).
    const api = process.env.EULERLAB_API || 'http://127.0.0.1:8000';
    return [{ source: '/api/:path*', destination: `${api}/api/:path*` }];
  },
};
// No other site may show the workbench inside its own page and collect the clicks (ADR-255).
nextConfig.headers = async () => [
  {
    source: '/:path*',
    headers: [
      { key: 'X-Frame-Options', value: 'SAMEORIGIN' },
      { key: 'Content-Security-Policy', value: "frame-ancestors 'self'" },
    ],
  },
];
export default nextConfig;
