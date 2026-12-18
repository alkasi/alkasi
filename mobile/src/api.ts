import * as SecureStore from "expo-secure-store";

// عنوان الخادم: يُضبط في .env بالمتغير EXPO_PUBLIC_API_URL
export const API_URL = process.env.EXPO_PUBLIC_API_URL ?? "http://localhost:8000";

const TOKEN_KEY = "salif.session";
let token: string | null = null;

export async function loadToken(): Promise<string | null> {
  // الجلسة محفوظة في Keychain / Keystore المشفّر، لا في التخزين العادي
  token = await SecureStore.getItemAsync(TOKEN_KEY);
  return token;
}

export async function saveToken(t: string) {
  token = t;
  await SecureStore.setItemAsync(TOKEN_KEY, t, {
    keychainAccessible: SecureStore.WHEN_UNLOCKED_THIS_DEVICE_ONLY,
  });
}

export async function clearToken() {
  token = null;
  await SecureStore.deleteItemAsync(TOKEN_KEY);
}

export function authHeaders(): Record<string, string> {
  return token ? { Authorization: `Bearer ${token}` } : {};
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

let onUnauthorized: () => void = () => {};
export function setUnauthorizedHandler(fn: () => void) {
  onUnauthorized = fn;
}

export async function api<T = any>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const { json, headers, ...rest } = init;
  const res = await fetch(`${API_URL}${path}`, {
    ...rest,
    headers: {
      ...authHeaders(),
      ...(json !== undefined ? { "Content-Type": "application/json" } : {}),
      ...(headers as Record<string, string>),
    },
    body: json !== undefined ? JSON.stringify(json) : rest.body,
  });
  if (res.status === 401 && token) {
    await clearToken();
    onUnauthorized();
  }
  if (!res.ok) {
    let msg = "صار خطأ، حاول مرة ثانية";
    try {
      const body = await res.json();
      if (typeof body.detail === "string") msg = body.detail;
    } catch {}
    throw new ApiError(res.status, msg);
  }
  if (res.status === 204) return undefined as T;
  return res.json();
}

// ---------- الأنواع ----------
export type Profile = {
  name: string;
  relationship: string;
  user_name: string;
  user_called_as: string;
  dialect: string;
  traits: string[];
  catchphrases: string[];
  memories: string[];
};

export type Persona = { id: string; profile: Profile; has_voice: boolean };

export type ChatMessage = { id?: string; role: "user" | "assistant"; content: string; speakToken?: string };

export type Support = { message: string; lines: { name: string; phone: string }[] };

export type Settings = { save_history: boolean; retention_days: number | null };
