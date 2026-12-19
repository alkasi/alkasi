import * as LocalAuthentication from "expo-local-authentication";
import { File, Paths } from "expo-file-system";
import * as Sharing from "expo-sharing";
import { ReactNode, useEffect, useState } from "react";
import { Alert, Pressable, StyleSheet, Switch, Text, View } from "react-native";
import { api, clearToken, Persona, Settings as SettingsT } from "../api";
import { getAppLock, setAppLock } from "../localPrefs";
import { colors } from "../theme";
import { Button, P, Screen, Title } from "../ui";

const RETENTION: { label: string; value: number | null }[] = [
  { label: "يوم", value: 1 },
  { label: "أسبوع", value: 7 },
  { label: "شهر", value: 30 },
  { label: "٩٠ يوم", value: 90 },
  { label: "سنة", value: 365 },
  { label: "بدون حذف", value: null },
];

function confirm(title: string, message: string, action: string): Promise<boolean> {
  return new Promise((resolve) =>
    Alert.alert(title, message, [
      { text: "إلغاء", style: "cancel", onPress: () => resolve(false) },
      { text: action, style: "destructive", onPress: () => resolve(true) },
    ]),
  );
}

export default function Settings({ persona, settings, onSettings, onEditPersona, onVoice, onBack, onLoggedOut }: {
  persona: Persona;
  settings: SettingsT;
  onSettings: (s: SettingsT) => void;
  onEditPersona: () => void;
  onVoice: () => void;
  onBack: () => void;
  onLoggedOut: () => void;
}) {
  const [lock, setLock] = useState(false);
  const [busy, setBusy] = useState("");

  useEffect(() => {
    getAppLock().then(setLock);
  }, []);

  const update = async (body: object) => {
    onSettings(await api<SettingsT>("/me/settings", { method: "PATCH", json: body }));
  };

  const toggleLock = async (on: boolean) => {
    if (on) {
      if (!(await LocalAuthentication.hasHardwareAsync()) || !(await LocalAuthentication.isEnrolledAsync())) {
        Alert.alert("غير متاح", "فعّل البصمة أو بصمة الوجه أو رمز القفل في جوالك أولاً.");
        return;
      }
      const r = await LocalAuthentication.authenticateAsync({ promptMessage: "تأكيد قفل التطبيق" });
      if (!r.success) return;
    }
    await setAppLock(on);
    setLock(on);
  };

  const exportData = async () => {
    setBusy("export");
    try {
      const data = await api("/me/export");
      const file = new File(Paths.cache, "salif-export.json");
      await file.write(JSON.stringify(data, null, 2));
      await Sharing.shareAsync(file.uri, { mimeType: "application/json", dialogTitle: "بياناتك" });
      file.delete(); // لا نترك نسخة على الجهاز
    } catch (e: any) {
      Alert.alert("خطأ", e.message);
    } finally {
      setBusy("");
    }
  };

  const clearChat = async () => {
    if (!(await confirm("حذف المحادثة", "تنحذف كل المحادثة نهائياً من خوادمنا.", "احذف"))) return;
    await api(`/personas/${persona.id}/messages`, { method: "DELETE" });
    Alert.alert("تم", "انحذفت المحادثة.");
  };

  const deleteVoice = async () => {
    if (!(await confirm("حذف الصوت", "ينحذف الصوت المستنسخ من مزود الصوت نهائياً.", "احذف"))) return;
    await api(`/personas/${persona.id}/voice`, { method: "DELETE" });
    Alert.alert("تم", "انحذف الصوت.");
  };

  const deleteAccount = async () => {
    if (!(await confirm("حذف الحساب نهائياً",
      "ينحذف كل شيء: الشخصية والصوت والمحادثات ومفتاح التشفير. ما نقدر نرجعها بعدين.", "احذف كل شيء"))) return;
    setBusy("delete");
    try {
      await api("/me", { method: "DELETE" });
      await setAppLock(false);
      await clearToken();
      onLoggedOut();
    } finally {
      setBusy("");
    }
  };

  const logout = async () => {
    await clearToken();
    onLoggedOut();
  };

  return (
    <Screen>
      <Pressable onPress={onBack} hitSlop={12}><Text style={s.back}>→ رجوع</Text></Pressable>
      <Title>الإعدادات والخصوصية</Title>

      <Section title="الشخصية">
        <Button title={`تعديل ${persona.profile.name}`} kind="secondary" onPress={onEditPersona} />
        <Button title={persona.has_voice ? "تغيير الصوت" : "إضافة الصوت"} kind="secondary" onPress={onVoice} />
        {persona.has_voice ? <Button title="حذف الصوت" kind="secondary" onPress={deleteVoice} /> : null}
      </Section>

      <Section title="المحادثات">
        <Row label="حفظ المحادثات" hint="إذا أوقفته، كل السوالف تصير «بدون حفظ»">
          <Switch value={settings.save_history} onValueChange={(v) => update({ save_history: v })} />
        </Row>
        <P muted>احذف المحادثات تلقائياً بعد:</P>
        <View style={s.chips}>
          {RETENTION.map((r) => {
            const active = settings.retention_days === r.value;
            return (
              <Pressable key={r.label} style={[s.chip, active && s.chipActive]}
                onPress={() => update(r.value === null ? { clear_retention: true } : { retention_days: r.value })}>
                <Text style={[s.chipText, active && { color: "#fff" }]}>{r.label}</Text>
              </Pressable>
            );
          })}
        </View>
        <Button title="حذف المحادثة الحالية" kind="secondary" onPress={clearChat} />
      </Section>

      <Section title="الجهاز">
        <Row label="قفل التطبيق" hint="يطلب البصمة أو الوجه كل مرة تفتحه">
          <Switch value={lock} onValueChange={toggleLock} />
        </Row>
      </Section>

      <Section title="بياناتك">
        <Button title="تنزيل نسخة من بياناتك" kind="secondary" onPress={exportData} loading={busy === "export"} />
        <Button title="تسجيل الخروج" kind="secondary" onPress={logout} />
        <Button title="حذف الحساب وكل البيانات" kind="danger" onPress={deleteAccount} loading={busy === "delete"} />
      </Section>
    </Screen>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <View style={s.section}>
      <Text style={s.sectionTitle}>{title}</Text>
      {children}
    </View>
  );
}

function Row({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <View style={s.row}>
      <View style={{ flex: 1 }}>
        <Text style={s.rowLabel}>{label}</Text>
        {hint ? <Text style={s.rowHint}>{hint}</Text> : null}
      </View>
      {children}
    </View>
  );
}

const s = StyleSheet.create({
  back: { color: colors.primary, fontSize: 16, marginBottom: 12, textAlign: "auto" },
  section: { backgroundColor: colors.card, borderRadius: 14, padding: 16, marginBottom: 16 },
  sectionTitle: { fontSize: 14, fontWeight: "700", color: colors.muted, marginBottom: 6, textAlign: "auto" },
  row: { flexDirection: "row", alignItems: "center", gap: 12, paddingVertical: 8 },
  rowLabel: { fontSize: 16, color: colors.text, textAlign: "auto" },
  rowHint: { fontSize: 13, color: colors.muted, marginTop: 2, textAlign: "auto" },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 8, marginBottom: 6 },
  chip: { paddingHorizontal: 14, paddingVertical: 8, borderRadius: 20, borderWidth: 1, borderColor: colors.border },
  chipActive: { backgroundColor: colors.primary, borderColor: colors.primary },
  chipText: { color: colors.text },
});
