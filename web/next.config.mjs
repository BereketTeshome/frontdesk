/** @type {import('next').NextConfig} */
const nextConfig = {
  env: {
    FRONTDESK_API_URL: process.env.FRONTDESK_API_URL ?? "http://localhost:8000",
  },
};

export default nextConfig;
