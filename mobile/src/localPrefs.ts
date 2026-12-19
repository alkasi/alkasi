import * as SecureStore from "./secureStore";

// إعدادات محلية على الجهاز فقط (لا تُرسل للخادم)
const LOCK_KEY = "salif.appLock";

export async function getAppLock(): Promise<boolean> {
  return (await SecureStore.getItem(LOCK_KEY)) === "1";
}

export async function setAppLock(on: boolean) {
  await SecureStore.setItem(LOCK_KEY, on ? "1" : "0");
}
