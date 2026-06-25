/** @type {import('next').NextConfig} */
const nextConfig = {
  output: "standalone",  // จำเป็นสำหรับ Docker multi-stage build
  env: {
    NEXT_PUBLIC_API_URL: process.env.NEXT_PUBLIC_API_URL || "http://localhost:4000",
  },
  // ปิด type checking ตอน build เพื่อให้เร็วขึ้น (demo mode)
  typescript: { ignoreBuildErrors: true },
  eslint: { ignoreDuringBuilds: true },
};

export default nextConfig;
