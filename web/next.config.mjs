/** @type {import('next').NextConfig} */
const nextConfig = {
  // Static export: the queue reads recorded agent output from a JSON file, so
  // there is no server to run. That keeps the public demo free to host and
  // instant to load, with no cold start in front of a visitor.
  output: "export",
  images: { unoptimized: true },
};

export default nextConfig;
