import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { VitePWA } from "vite-plugin-pwa";

export default defineConfig({
  plugins: [
    react(),
    VitePWA({
      registerType: "prompt", // never reload the page mid-run; the app asks first
      injectRegister: null,
      includeAssets: ["icons/favicon.svg", "icons/apple-touch-icon.png", "robots.txt"],
      manifest: {
        id: "/",
        name: "Rebel Run — Marathon Quest",
        short_name: "Rebel Run",
        description: "A gamified marathon quest across the galaxy.",
        start_url: "/",
        scope: "/",
        display: "standalone",
        orientation: "portrait",
        background_color: "#03040b",
        theme_color: "#03040b",
        categories: ["health", "fitness", "sports"],
        icons: [
          { src: "/icons/icon-192.png", sizes: "192x192", type: "image/png" },
          { src: "/icons/icon-512.png", sizes: "512x512", type: "image/png" },
          { src: "/icons/maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
        ],
      },
      workbox: {
        globPatterns: ["**/*.{js,css,html,svg,png,woff2}"],
        // Latin font subsets only; other scripts still load on demand via unicode-range.
        globIgnores: ["**/*cyrillic*", "**/*greek*", "**/*vietnamese*"],
        navigateFallback: "/index.html",
        navigateFallbackDenylist: [/^\/api\//, /^\/cal\//],
        cleanupOutdatedCaches: true,
        runtimeCaching: [],
      },
      devOptions: { enabled: false },
    }),
  ],
  server: {
    port: 5173,
    proxy: {
      "/api": { target: "http://127.0.0.1:5000", changeOrigin: false },
      "/cal": { target: "http://127.0.0.1:5000", changeOrigin: false },
    },
  },
  build: { target: "es2022", sourcemap: false },
});
