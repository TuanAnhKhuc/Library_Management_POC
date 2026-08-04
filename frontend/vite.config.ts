import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: true,
    port: 5173,
    // Bind mount qua podman machine (macOS) không đẩy được fsevents vào container,
    // phải polling để HMR nhận đúng thay đổi file.
    watch: {
      usePolling: true,
      interval: 300,
    },
  },
});
