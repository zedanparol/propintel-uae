import type { NextConfig } from "next";

// GitHub Pages serves plain files under /propintel-uae, with no server and no API. The workflow
// .github/workflows/pages.yml sets GITHUB_PAGES for that build only. Every other build (local,
// Docker, Vercel) keeps the server features below.
const forGitHubPages = process.env.GITHUB_PAGES === "true";

const serverConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
};

const pagesConfig: NextConfig = {
  output: "export",
  basePath: "/propintel-uae",
  trailingSlash: true,
};

const nextConfig: NextConfig = {
  ...(forGitHubPages ? pagesConfig : serverConfig),
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
