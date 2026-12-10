// Runtime configuration for Vercel deployment and local development.
// On Vercel, you may optionally set Environment Variable VITE_API_URL
// (for example: https://local-ai-vggm.onrender.com) and vercel.json will inject it.
const DEFAULT_RENDER_API_URL = "https://local-ai-vggm.onrender.com";

window.APP_CONFIG = {
  VITE_API_URL: DEFAULT_RENDER_API_URL,
  API_BASE_URL:
    window.location.protocol === "file:" ||
    window.location.hostname === "localhost" ||
    window.location.hostname === "127.0.0.1"
      ? "http://127.0.0.1:8000"
      : DEFAULT_RENDER_API_URL,
};
