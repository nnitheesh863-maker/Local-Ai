// Runtime configuration for Vercel deployment and local development.
// Replace the Render URL below with your deployed Render web service URL,
// or update it live inside the app's "Backend Endpoint" settings modal.
window.APP_CONFIG = {
  API_BASE_URL:
    window.location.protocol === "file:" ||
    window.location.hostname === "localhost" ||
    window.location.hostname === "127.0.0.1"
      ? "http://127.0.0.1:8000"
      : "https://YOUR-RENDER-SERVICE.onrender.com",
};
