import { Platform } from 'react-native';
import * as SecureStore from 'expo-secure-store';

// Who is logged in: { token, username, role }.
// Phones keep it in SecureStore (encrypted). SecureStore doesn't work on web, so web uses localStorage.
const SESSION_KEY = 'bm_agricare_session';
const isWeb = Platform.OS === 'web';

export async function getSession() {
  const saved = isWeb ? localStorage.getItem(SESSION_KEY) : await SecureStore.getItemAsync(SESSION_KEY);
  try {
    return saved ? JSON.parse(saved) : null;
  } catch {
    return null; // damaged, so treat it as logged out
  }
}

export async function saveSession(session) {
  const value = JSON.stringify(session);
  if (isWeb) localStorage.setItem(SESSION_KEY, value);
  else await SecureStore.setItemAsync(SESSION_KEY, value);
}

export async function clearSession() {
  if (isWeb) localStorage.removeItem(SESSION_KEY);
  else await SecureStore.deleteItemAsync(SESSION_KEY);
}
