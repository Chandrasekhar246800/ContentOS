import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  transpilePackages: ["@contentos/api-contracts"],
};

export default nextConfig;
