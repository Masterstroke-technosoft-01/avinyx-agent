import type { NextConfig } from "next";

const backendOrigin = (process.env.BACKEND_URL || "http://127.0.0.1:8001").replace(/\/+$/, "");

const nextConfig: NextConfig = {
  // Let the dev server serve its scripts/HMR to Cloudflare quick-tunnel URLs (mobile testing)
  allowedDevOrigins: ["*.trycloudflare.com"],
  devIndicators: false, // hides the Next.js "N" button in development; errors are still shown
  experimental: {
    // Videos have no upload size limit; proxy.ts would otherwise buffer only the first 10 MB of the body
    proxyClientMaxBodySize: "4gb",
    // Videos are analysed at 60 frames per minute (~1.5-2 min of analysis per minute of video); default is 30 s
    proxyTimeout: 3 * 60 * 60 * 1000,
  },
  async headers() {
    return [
      {
        source: "/sw.js",
        headers: [
          { key: "Cache-Control", value: "no-cache, no-store, must-revalidate" },
          { key: "Service-Worker-Allowed", value: "/" },
        ],
      },
      {
        source: "/widget",
        headers: [
          { key: "Content-Security-Policy", value: "frame-ancestors *" },
        ],
      },
      {
        source: "/widget.js",
        headers: [
          { key: "Access-Control-Allow-Origin", value: "*" },
          { key: "Cache-Control", value: "no-cache, no-store, must-revalidate" },
        ],
      },
    ];
  },
  async rewrites() {
    return [
      // Swagger on the frontend address, so one tunnel (port 4000) serves the app and the API docs
      { source: "/docs", destination: `${backendOrigin}/docs` },
      { source: "/api/v1/:path*", destination: `${backendOrigin}/api/v1/:path*` },
      {
        source: "/api/backend/:path*",
        destination: `${backendOrigin}/api/v1/:path*`,
      },
      {
        source: "/uploads/:path*",
        destination: `${backendOrigin}/uploads/:path*`,
      },
    ];
  },
};

export default nextConfig;
