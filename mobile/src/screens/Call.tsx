import {
  AudioPlayer,
  AudioStreamBuffer,
  createAudioPlayer,
  requestRecordingPermissionsAsync,
  setAudioModeAsync,
  useAudioStream,
} from "expo-audio";
import { File, Paths } from "expo-file-system";
import { useCallback, useEffect, useRef, useState } from "react";
import { Linking, Pressable, StyleSheet, Text, View } from "react-native";
import { API_URL, loadToken, Persona, Support } from "../api";
import { colors } from "../theme";
import { Vad } from "../vad";

type Phase = "connecting" | "listening" | "hearing" | "thinking" | "speaking" | "ended";

const PHASE_TEXT: Record<Phase, string> = {
  connecting: "يتصل…",
  listening: "يسمعك… تكلّم",
  hearing: "يسمعك…",
  thinking: "يفكر…",
  speaking: "يتكلم…",
  ended: "انتهت المكالمة",
};

const SAMPLE_RATE = 16000;

export default function Call({ persona, ephemeral, onEnd }: {
  persona: Persona;
  ephemeral: boolean;
  onEnd: () => void;
}) {
  const [phase, setPhase] = useState<Phase>("connecting");
  const [muted, setMuted] = useState(false);
  const [seconds, setSeconds] = useState(0);
  const [lastHeard, setLastHeard] = useState("");
  const [lastSaid, setLastSaid] = useState("");
  const [notice, setNotice] = useState("");
  const [support, setSupport] = useState<Support | null>(null);
  const [error, setError] = useState("");

  const ws = useRef<WebSocket | null>(null);
  const vad = useRef(new Vad());
  const mutedRef = useRef(false);
  const playing = useRef(false);
  const queue = useRef<File[]>([]);
  const player = useRef<AudioPlayer | null>(null);
  const awaitingReply = useRef(false);

  // ---------- تشغيل صوت الرد ----------
  const stopPlayback = useCallback(() => {
    player.current?.remove();
    player.current = null;
    for (const f of queue.current) {
      try { f.delete(); } catch {}
    }
    queue.current = [];
    playing.current = false;
  }, []);

  const playNext = useCallback(() => {
    const file = queue.current.shift();
    if (!file) {
      playing.current = false;
      if (!awaitingReply.current) setPhase("listening");
      return;
    }
    playing.current = true;
    setPhase("speaking");
    const p = createAudioPlayer(file.uri);
    player.current = p;
    p.addListener("playbackStatusUpdate", (st) => {
      if (st.didJustFinish) {
        p.remove();
        try { file.delete(); } catch {} // ما نخلي أي صوت على الجهاز
        if (player.current === p) player.current = null;
        playNext();
      }
    });
    p.play();
  }, []);

  const enqueueAudio = useCallback(async (b64: string, seq: number) => {
    const f = new File(Paths.cache, `call-${Date.now()}-${seq}.mp3`);
    await f.write(b64, { encoding: "base64" });
    queue.current.push(f);
    if (!playing.current) playNext();
  }, [playNext]);

  // ---------- الميكروفون ----------
  const send = (data: string | ArrayBuffer) => {
    if (ws.current?.readyState === WebSocket.OPEN) ws.current.send(data);
  };

  const onBuffer = useCallback((b: AudioStreamBuffer) => {
    if (mutedRef.current || !ws.current) return;
    const talking = playing.current;
    for (const e of vad.current.push(b.data, b.sampleRate, talking)) {
      if (e.type === "speech_start") {
        if (talking || awaitingReply.current) {
          // مقاطعة: أوقف الرد الحالي واسمع المستخدم
          stopPlayback();
          awaitingReply.current = false;
          send(JSON.stringify({ type: "interrupt" }));
        }
        setPhase("hearing");
        e.preroll.forEach((p) => send(p));
      } else if (e.type === "audio") {
        send(e.data);
      } else {
        awaitingReply.current = true;
        setPhase("thinking");
        send(JSON.stringify({ type: "end_turn" }));
      }
    }
  }, [stopPlayback]);

  const { stream } = useAudioStream({ sampleRate: SAMPLE_RATE, channels: 1, encoding: "int16", onBuffer });

  // ---------- الاتصال ----------
  const cleanup = useCallback(() => {
    send(JSON.stringify({ type: "hangup" }));
    ws.current?.close();
    ws.current = null;
    try { stream.stop(); } catch {}
    stopPlayback();
    vad.current.reset();
    setPhase("ended");
  }, [stream, stopPlayback]);

  const hangup = useCallback(() => {
    cleanup();
    onEnd();
  }, [cleanup, onEnd]);

  useEffect(() => {
    let closed = false;
    (async () => {
      const perm = await requestRecordingPermissionsAsync();
      if (!perm.granted) {
        setError("نحتاج إذن الميكروفون عشان تقدر تكلّمه. فعّله من إعدادات الجوال.");
        return;
      }
      await setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true, shouldRouteThroughEarpiece: false });
      const token = await loadToken();
      const socket = new WebSocket(`${API_URL.replace(/^http/, "ws")}/personas/${persona.id}/call`);
      ws.current = socket;
      socket.onopen = () => socket.send(JSON.stringify({ type: "start", token, sample_rate: SAMPLE_RATE, ephemeral }));
      socket.onmessage = async (ev) => {
        const m = JSON.parse(ev.data);
        switch (m.type) {
          case "ready":
            await stream.start();
            setPhase("listening");
            break;
          case "transcript":
            setLastHeard(m.text);
            break;
          case "reply_text":
            setLastSaid(m.text);
            break;
          case "audio":
            enqueueAudio(m.data, m.seq);
            break;
          case "turn_done":
            awaitingReply.current = false;
            if (!playing.current) setPhase("listening");
            break;
          case "support":
            setSupport({ message: m.message, lines: m.lines });
            break;
          case "notice":
            setNotice(m.message);
            break;
          case "error":
            setError(m.message);
            awaitingReply.current = false;
            if (!playing.current) setPhase("listening");
            break;
          case "ended":
            // نبقى على الشاشة حتى يقرأ الرسالة، ثم يرجع بنفسه
            setNotice(m.message ?? "");
            cleanup();
            break;
        }
      };
      socket.onclose = () => {
        if (!closed) {
          try { stream.stop(); } catch {}
          setPhase("ended");
        }
      };
    })();
    return () => {
      closed = true;
      ws.current?.close();
      try { stream.stop(); } catch {}
      stopPlayback();
      setAudioModeAsync({ allowsRecording: false });
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const t = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => clearInterval(t);
  }, []);

  const toggleMute = () => {
    mutedRef.current = !muted;
    if (!muted) {
      vad.current.reset();
      if (phase === "hearing") send(JSON.stringify({ type: "interrupt" }));
    }
    setMuted(!muted);
  };

  const mmss = `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;

  return (
    <View style={s.root}>
      <Text style={s.disclosure}>مكالمة مع صوت بالذكاء الاصطناعي، مو الشخص نفسه</Text>
      <View style={s.center}>
        <View style={[s.avatar, phase === "speaking" && s.avatarSpeaking]}>
          <Text style={s.avatarText}>{persona.profile.name.slice(0, 1)}</Text>
        </View>
        <Text style={s.name}>{persona.profile.name}</Text>
        <Text style={s.phase}>{muted ? "الميكروفون مكتوم" : PHASE_TEXT[phase]} · {mmss}</Text>
        {ephemeral ? <Text style={s.small}>👻 بدون حفظ</Text> : null}
        {lastHeard ? <Text style={s.heard}>أنت: {lastHeard}</Text> : null}
        {lastSaid ? <Text style={s.said}>{lastSaid}</Text> : null}
      </View>

      {notice ? <Text style={s.notice}>{notice}</Text> : null}
      {error ? <Text style={s.error}>{error}</Text> : null}
      {support ? (
        <View style={s.support}>
          <Text style={s.supportText}>{support.message}</Text>
          {support.lines.map((l) => (
            <Pressable key={l.phone} onPress={() => Linking.openURL(`tel:${l.phone}`)}>
              <Text style={s.supportLine}>📞 {l.name}: {l.phone}</Text>
            </Pressable>
          ))}
        </View>
      ) : null}

      <Text style={s.tip}>للمحادثة الأوضح استخدم سماعات</Text>
      <View style={s.controls}>
        <Pressable onPress={toggleMute} style={[s.ctrl, muted && { backgroundColor: colors.text }]} accessibilityLabel="كتم">
          <Text style={s.ctrlIcon}>{muted ? "🔇" : "🎙️"}</Text>
        </Pressable>
        {phase === "speaking" ? (
          <Pressable onPress={() => { stopPlayback(); awaitingReply.current = false; send(JSON.stringify({ type: "interrupt" })); setPhase("listening"); }}
            style={s.ctrl} accessibilityLabel="قاطع">
            <Text style={s.ctrlIcon}>✋</Text>
          </Pressable>
        ) : null}
        <Pressable onPress={hangup} style={[s.ctrl, s.hang]} accessibilityLabel="إنهاء المكالمة">
          <Text style={s.ctrlIcon}>📞</Text>
        </Pressable>
      </View>
    </View>
  );
}

const s = StyleSheet.create({
  root: { flex: 1, backgroundColor: "#2B2620", paddingTop: 60, paddingBottom: 40, paddingHorizontal: 24 },
  disclosure: { color: "#BFB3A5", fontSize: 12, textAlign: "center" },
  center: { flex: 1, alignItems: "center", justifyContent: "center" },
  avatar: { width: 120, height: 120, borderRadius: 60, backgroundColor: colors.primary, alignItems: "center", justifyContent: "center", borderWidth: 4, borderColor: "transparent" },
  avatarSpeaking: { borderColor: "#E8C9A0" },
  avatarText: { color: "#fff", fontSize: 48, fontWeight: "700" },
  name: { color: "#fff", fontSize: 26, fontWeight: "700", marginTop: 18 },
  phase: { color: "#D9CFC3", fontSize: 16, marginTop: 6 },
  small: { color: "#BFB3A5", fontSize: 13, marginTop: 4 },
  heard: { color: "#BFB3A5", fontSize: 14, marginTop: 24, textAlign: "center" },
  said: { color: "#fff", fontSize: 18, lineHeight: 28, marginTop: 10, textAlign: "center" },
  notice: { color: "#E8C9A0", textAlign: "center", marginBottom: 10 },
  error: { color: "#FFB4AB", textAlign: "center", marginBottom: 10 },
  support: { backgroundColor: colors.support, borderRadius: 12, padding: 12, marginBottom: 12 },
  supportText: { color: colors.text, marginBottom: 4, textAlign: "auto" },
  supportLine: { color: colors.primary, fontWeight: "600", paddingVertical: 3, textAlign: "auto" },
  tip: { color: "#8F8579", fontSize: 12, textAlign: "center", marginBottom: 14 },
  controls: { flexDirection: "row", justifyContent: "center", gap: 28 },
  ctrl: { width: 68, height: 68, borderRadius: 34, backgroundColor: "#4A4038", alignItems: "center", justifyContent: "center" },
  hang: { backgroundColor: "#C62828", transform: [{ rotate: "135deg" }] },
  ctrlIcon: { fontSize: 28 },
});
