import tailwindcss from "@tailwindcss/vite";
import adapter from "@sveltejs/adapter-cloudflare";
import { sveltekit } from "@sveltejs/kit/vite";
import { defineConfig } from "vite";

const previewing = process.env.TSDHN_PREVIEW === "1";

export default defineConfig({
  // Preview takes variables from the launcher, not from `.env` files.
  // SvelteKit reads `env.dir`, so preview points it to an empty directory.
  envDir: previewing ? false : undefined,
  // Preview requests may use any host name on the network.
  server: previewing ? { allowedHosts: true } : {},
  plugins: [
    tailwindcss(),
    sveltekit({
      compilerOptions: {
        // Enable runes for project files, not for dependencies.
        runes: ({ filename }) =>
          filename.split(/[/\\]/u).includes("node_modules") ? undefined : true,
      },
      // Preview starts from an empty database each time.
      adapter: adapter({ persistState: !previewing, remoteBindings: false }),
      env: previewing ? { dir: ".svelte-kit/no-env" } : {},
    }),
  ],
});
