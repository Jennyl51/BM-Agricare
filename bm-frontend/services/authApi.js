import { apiRequest } from "./api";
import { clearSession, saveSession } from "./storage";

// POST /auth/login. role is 'retailer' or 'tce', from the login page they used.
export async function login(username, password, role) {
  const data = await apiRequest("/auth/login", "POST", { username, password });
  await saveSession({ token: data.access_token, username: username.trim().toLowerCase(), role });
  return data;
}

export function logout() {
  return clearSession();
}

// POST /auth/signup
export function signup(payload) {
  return apiRequest("/auth/signup", "POST", payload);
}
