/**
 * Base URLs for the robot endpoints.
 *
 * In production the dashboard is served from Vercel (dashboard.example.com)
 * and the robot is at robot.example.com (Cloudflare Tunnel). Because these
 * are different origins, we use `credentials: "include"` on every fetch so
 * the Cloudflare Access cookie is forwarded.
 *
 * In local dev Vite proxies /api, /control, /webrtc to the Pi, so we can use
 * relative paths.
 */

const ROBOT_ORIGIN = import.meta.env.VITE_ROBOT_ORIGIN || "";

export const API_BASE = ROBOT_ORIGIN;   // "" in dev (use Vite proxy), "https://robot.example.com" in prod

export function apiUrl(path: string): string {
  return `${API_BASE}${path}`;
}

export function wsUrl(path: string): string {
  if (!ROBOT_ORIGIN) {
    // Dev: use same-origin WS via Vite proxy
    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    return `${proto}//${window.location.host}${path}`;
  }
  const url = new URL(ROBOT_ORIGIN);
  const proto = url.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${url.host}${path}`;
}
