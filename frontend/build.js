const fs = require("fs");

const raw = process.env.VITE_API_URL;
if (!raw) process.exit(0);

const url = raw.trim().replace(/\/+$/, "");
const configPath = "config.js";
const updated = fs
  .readFileSync(configPath, "utf8")
  .replace(/const DEFAULT_RENDER_API_URL = [^;]*;/, `const DEFAULT_RENDER_API_URL = ${JSON.stringify(url)};`);

fs.writeFileSync(configPath, updated);
