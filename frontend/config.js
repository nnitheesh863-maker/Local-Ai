// Runtime configuration for Vercel deployment and local development.
// Points to localhost during local dev, and to your live Render service on Vercel.
window.APP_CONFIG = {
  API_BASE_URL:
    window.location.protocol === "file:" ||
    window.location.hostname === "localhost" ||
    window.location.hostname === "127.0.0.1"
      ? "http://127.0.0.1:8000"
      : "https://local-ai-vggm.onrender.com",
};
