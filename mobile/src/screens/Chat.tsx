import { AudioPlayer, createAudioPlayer } from "expo-audio";
import { useEffect, useRef, useState } from "react";
import {
  FlatList,
  KeyboardAvoidingView,
  Linking,
  Platform,
  Pressable,
  StyleSheet,
  Switch,
  Text,
  TextInput,
  View,
} from "react-native";
import { api, API_URL, authHeaders, ChatMessage, Persona, Settings, Support } from "../api";
import { colors } from "../theme";

export default function Chat({ persona, settings, onOpenSettings, onCall }: {
  persona: Persona;
  settings: Settings;
  onOpenSettings: () => void;
  onCall: (ephemeral: boolean) => void;
}) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  // بدون حفظ: إجباري إذا أوقف المستخدم حفظ المحادثات من الإعدادات
  const [ephemeral, setEphemeral] = useState(!settings.save_history);
  const [support, setSupport] = useState<Support | null>(null);
  const [error, setError] = useState("");
  const player = useRef<AudioPlayer | null>(null);
  const list = useRef<FlatList<ChatMessage>>(null);

  useEffect(() => {
    setEphemeral(!settings.save_history);
  }, [settings.save_history]);

  useEffect(() => {
    if (ephemeral) {
      setMessages([]);
      return;
    }
    api<ChatMessage[]>(`/personas/${persona.id}/messages`).then(setMessages).catch(() => {});
  }, [persona.id, ephemeral]);

  useEffect(() => () => player.current?.remove(), []);

  const speak = (token: string) => {
    player.current?.remove();
    // الصوت يُبث مباشرة ولا يُحفظ على الجهاز
    const p = createAudioPlayer({
      uri: `${API_URL}/personas/${persona.id}/speak`,
      headers: { ...authHeaders(), "X-Speak-Token": token },
    });
    player.current = p;
    p.play();
  };

  const send = async () => {
    const msg = text.trim();
    if (!msg || sending) return;
    setText("");
    setError("");
    setSending(true);
    const history = messages.map(({ role, content }) => ({ role, content }));
    setMessages((m) => [...m, { role: "user", content: msg }]);
    try {
      const r = await api<{ reply: string; speak_token?: string; support?: Support }>(
        `/personas/${persona.id}/chat`,
        { method: "POST", json: { message: msg, ephemeral, history: ephemeral ? history.slice(-20) : [] } },
      );
      setMessages((m) => [...m, { role: "assistant", content: r.reply, speakToken: r.speak_token }]);
      if (r.support) setSupport(r.support);
      if (r.speak_token) speak(r.speak_token);
    } catch (e: any) {
      setError(e.message);
      setMessages((m) => m.slice(0, -1));
      setText(msg);
    } finally {
      setSending(false);
    }
  };

  return (
    <KeyboardAvoidingView style={{ flex: 1, backgroundColor: colors.bg }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
      <View style={s.header}>
        <View style={{ flex: 1 }}>
          <Text style={s.name}>{persona.profile.name}</Text>
          <Text style={s.disclosure}>صوت وذكرى بالذكاء الاصطناعي، مو الشخص نفسه</Text>
        </View>
        {persona.has_voice ? (
          <Pressable onPress={() => { player.current?.remove(); player.current = null; onCall(ephemeral); }}
            accessibilityLabel="اتصال" hitSlop={12} style={{ marginEnd: 18 }}>
            <Text style={{ fontSize: 24 }}>📞</Text>
          </Pressable>
        ) : null}
        <Pressable onPress={onOpenSettings} accessibilityLabel="الإعدادات" hitSlop={12}>
          <Text style={{ fontSize: 24 }}>⚙️</Text>
        </Pressable>
      </View>

      <View style={s.modeBar}>
        <Text style={s.modeText}>{ephemeral ? "👻 بدون حفظ: المحادثة تختفي أول ما تطلع" : "💾 المحادثة محفوظة ومشفّرة"}</Text>
        <Switch value={ephemeral} onValueChange={setEphemeral} disabled={!settings.save_history}
          accessibilityLabel="وضع بدون حفظ" />
      </View>

      {support ? (
        <View style={s.support}>
          <Text style={s.supportText}>{support.message}</Text>
          {support.lines.map((l) => (
            <Pressable key={l.phone} onPress={() => Linking.openURL(`tel:${l.phone}`)}>
              <Text style={s.supportLine}>📞 {l.name}: {l.phone}</Text>
            </Pressable>
          ))}
          <Pressable onPress={() => setSupport(null)}><Text style={s.dismiss}>إخفاء</Text></Pressable>
        </View>
      ) : null}

      <FlatList
        ref={list}
        data={messages}
        keyExtractor={(m, i) => m.id ?? `${i}`}
        contentContainerStyle={{ padding: 14, gap: 8 }}
        onContentSizeChange={() => list.current?.scrollToEnd({ animated: true })}
        renderItem={({ item }) => (
          <View style={[s.bubble, item.role === "user" ? s.userBubble : s.botBubble]}>
            <Text style={[s.bubbleText, item.role === "user" && { color: "#fff" }]}>{item.content}</Text>
            {item.speakToken ? (
              <Pressable onPress={() => speak(item.speakToken!)} hitSlop={8}>
                <Text style={s.play}>▶︎ اسمع</Text>
              </Pressable>
            ) : null}
          </View>
        )}
      />

      {error ? <Text style={s.error}>{error}</Text> : null}
      <View style={s.inputRow}>
        <TextInput style={s.input} value={text} onChangeText={setText} placeholder="اكتب له…"
          placeholderTextColor={colors.muted} multiline maxLength={2000} />
        <Pressable onPress={send} disabled={sending || !text.trim()} style={[s.send, (sending || !text.trim()) && { opacity: 0.4 }]}>
          <Text style={{ color: "#fff", fontWeight: "700" }}>{sending ? "…" : "إرسال"}</Text>
        </Pressable>
      </View>
    </KeyboardAvoidingView>
  );
}

const s = StyleSheet.create({
  header: { flexDirection: "row", alignItems: "center", paddingTop: 56, paddingHorizontal: 18, paddingBottom: 10, backgroundColor: colors.card, borderBottomWidth: 1, borderColor: colors.border },
  name: { fontSize: 20, fontWeight: "700", color: colors.text, textAlign: "left" },
  disclosure: { fontSize: 12, color: colors.muted, marginTop: 2, textAlign: "left" },
  modeBar: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", paddingHorizontal: 18, paddingVertical: 8 },
  modeText: { fontSize: 13, color: colors.muted, flex: 1, textAlign: "left" },
  support: { margin: 12, padding: 14, borderRadius: 12, backgroundColor: colors.support, borderWidth: 1, borderColor: "#F0C987" },
  supportText: { fontSize: 15, color: colors.text, marginBottom: 6, textAlign: "left" },
  supportLine: { fontSize: 15, color: colors.primary, fontWeight: "600", paddingVertical: 4, textAlign: "left" },
  dismiss: { color: colors.muted, marginTop: 6, textAlign: "left" },
  bubble: { maxWidth: "82%", padding: 12, borderRadius: 16 },
  userBubble: { alignSelf: "flex-start", backgroundColor: colors.userBubble },
  botBubble: { alignSelf: "flex-end", backgroundColor: colors.botBubble, borderWidth: 1, borderColor: colors.border },
  bubbleText: { fontSize: 16, lineHeight: 24, color: colors.text, textAlign: "left" },
  play: { color: colors.primary, marginTop: 6, fontWeight: "600", textAlign: "left" },
  error: { color: colors.danger, paddingHorizontal: 16, textAlign: "left" },
  inputRow: { flexDirection: "row", gap: 8, padding: 10, paddingBottom: 28, backgroundColor: colors.card, borderTopWidth: 1, borderColor: colors.border },
  input: { flex: 1, minHeight: 44, maxHeight: 120, borderRadius: 22, paddingHorizontal: 16, paddingVertical: 10, backgroundColor: colors.bg, fontSize: 16, color: colors.text, textAlign: "right" },
  send: { backgroundColor: colors.primary, borderRadius: 22, paddingHorizontal: 18, justifyContent: "center" },
});
