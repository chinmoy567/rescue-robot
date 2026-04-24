import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    // Dev proxy so `fetch("/api/…")` and `new WebSocket("/control/ws")` work
    // when running the Pi locally on the network.
    proxy: {
      "/api":      { target: "http://robot.local", changeOrigin: true, secure: false },
      "/control":  { target: "ws://robot.local",   ws: true,           changeOrigin: true },
      "/webrtc":   { target: "http://robot.local", changeOrigin: true, secure: false },
    },
  },
  build: {
    target: "es2022",
    sourcemap: true,
  },
});
