import { apiRequest } from "./api";
import { clearSession, saveSession } from "./storage";

// POST /auth/login. role is 'retailer' or 'tce', from the login page they used.
export async function login(username, password, role) {
  // No old token here, or a wrong password (also a 401) would look like an expired login.
  const data = await apiRequest("/auth/login", "POST", { username, password }, { useAuth: false });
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
