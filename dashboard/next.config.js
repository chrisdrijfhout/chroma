/** @type {import('next').NextConfig} */
const nextConfig = {
  experimental: {
    serverComponentsExternalPackages: ["@react-pdf/renderer", "pdfkit", "fontkit"],
    outputFileTracingIncludes: {
      "/api/export-deal-pdf": [
        "./node_modules/pdfkit/**/*",
        "./node_modules/@react-pdf/**/*",
        "./node_modules/fontkit/**/*",
      ],
    },
  },
};
module.exports = nextConfig;
