// على الجوال: Keychain (iOS) / Keystore (أندرويد) المشفّر
import * as SecureStore from "expo-secure-store";

export const getItem = (key: string) => SecureStore.getItemAsync(key);
export const setItem = (key: string, value: string) =>
  SecureStore.setItemAsync(key, value, { keychainAccessible: SecureStore.WHEN_UNLOCKED_THIS_DEVICE_ONLY });
export const deleteItem = (key: string) => SecureStore.deleteItemAsync(key);
