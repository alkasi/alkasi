import * as DocumentPicker from "expo-document-picker";
import { File } from "expo-file-system";
import { useState } from "react";
import { Text } from "react-native";
import { API_URL, authHeaders, Persona } from "../api";
import { colors } from "../theme";
import { Button, ErrorText, P, Screen, Title } from "../ui";

export default function VoiceUpload({ persona, onDone, onSkip }: {
  persona: Persona;
  onDone: () => void;
  onSkip: () => void;
}) {
  const [files, setFiles] = useState<DocumentPicker.DocumentPickerAsset[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const pick = async () => {
    const r = await DocumentPicker.getDocumentAsync({ type: "audio/*", multiple: true, copyToCacheDirectory: true });
    if (!r.canceled) setFiles(r.assets);
  };

  const upload = async () => {
    setBusy(true);
    setError("");
    try {
      const form = new FormData();
      for (const f of files) {
        // صيغة React Native لرفع ملف من الجهاز
        form.append("files", { uri: f.uri, name: f.name, type: f.mimeType ?? "audio/mpeg" } as any);
      }
      const res = await fetch(`${API_URL}/personas/${persona.id}/voice`, {
        method: "POST", headers: authHeaders(), body: form,
      });
      if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail ?? "تعذّر رفع الصوت");
      // امسح النسخ المؤقتة اللي سواها منتقي الملفات على الجهاز
      for (const f of files) {
        try { new File(f.uri).delete(); } catch {}
      }
      setFiles([]);
      onDone();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Screen>
      <Title>صوت {persona.profile.name}</Title>
      <P>اختر رسائل صوتية له، مجموعها دقيقة إلى ثلاث دقائق.</P>
      <P muted>
        • صوته هو وحده، بدون موسيقى أو أصوات ثانية.{"\n"}
        • من واتساب: افتح المحادثة ← الملف الصوتي ← مشاركة ← حفظ في الملفات.{"\n"}
        • التسجيلات ما تنحفظ عندنا. تنرسل للاستنساخ وتنحذف مباشرة.
      </P>
      <Button title={files.length ? `تم اختيار ${files.length} ملف — تغيير` : "اختر التسجيلات"} kind="secondary" onPress={pick} />
      {files.map((f) => (
        <Text key={f.uri} style={{ color: colors.muted, marginTop: 6, textAlign: "left" }}>🎵 {f.name}</Text>
      ))}
      <ErrorText>{error}</ErrorText>
      <Button title="استنسخ الصوت" onPress={upload} loading={busy} disabled={!files.length} />
      <Button title="لاحقاً (سوالف كتابة فقط)" kind="secondary" onPress={onSkip} />
    </Screen>
  );
}
