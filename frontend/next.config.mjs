/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // Allow remote video thumbnails from any host (YouTube/Instagram CDNs).
  images: { unoptimized: true },
};

export default nextConfig;
