// نسخة الويب (للتطوير فقط): في الذاكرة، لا تُحفظ في المتصفح، وتنمسح عند إغلاق الصفحة
const mem = new Map<string, string>();

export const getItem = async (key: string) => mem.get(key) ?? null;
export const setItem = async (key: string, value: string) => void mem.set(key, value);
export const deleteItem = async (key: string) => void mem.delete(key);
