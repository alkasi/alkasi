import * as SecureStore from "expo-secure-store";

// إعدادات محلية على الجهاز فقط (لا تُرسل للخادم)
const LOCK_KEY = "salif.appLock";

export async function getAppLock(): Promise<boolean> {
  return (await SecureStore.getItemAsync(LOCK_KEY)) === "1";
}

export async function setAppLock(on: boolean) {
  await SecureStore.setItemAsync(LOCK_KEY, on ? "1" : "0");
}
