import * as LocalAuthentication from "expo-local-authentication";
import { StatusBar } from "expo-status-bar";
import { ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { ActivityIndicator, AppState, StyleSheet, Text, View } from "react-native";
import { api, loadToken, Persona, setUnauthorizedHandler, Settings as SettingsT } from "./src/api";
import { getAppLock } from "./src/localPrefs";
import Call from "./src/screens/Call";
import Chat from "./src/screens/Chat";
import Login from "./src/screens/Login";
import PersonaSetup from "./src/screens/PersonaSetup";
import PrivacyIntro from "./src/screens/PrivacyIntro";
import Settings from "./src/screens/Settings";
import VoiceUpload from "./src/screens/VoiceUpload";
import { colors } from "./src/theme";
import { Button } from "./src/ui";

type Route = "loading" | "login" | "intro" | "setup" | "voice" | "chat" | "call" | "settings" | "edit";

export default function App() {
  const [route, setRoute] = useState<Route>("loading");
  const [persona, setPersona] = useState<Persona | null>(null);
  const [settings, setSettings] = useState<SettingsT>({ save_history: true, retention_days: 90 });
  const [locked, setLocked] = useState(false);
  // يغطي الشاشة لما يطلع المستخدم من التطبيق، فما تبان المحادثة في قائمة التطبيقات المفتوحة
  const [covered, setCovered] = useState(false);
  const voiceReturn = useRef<Route>("chat");
  const [callEphemeral, setCallEphemeral] = useState(false);

  const loadAccount = useCallback(async () => {
    const [me, personas] = await Promise.all([api<SettingsT>("/me"), api<Persona[]>("/personas")]);
    setSettings(me);
    if (personas.length) {
      setPersona(personas[0]);
      setRoute("chat");
    } else {
      setRoute("intro");
    }
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      setPersona(null);
      setRoute("login");
    });
    (async () => {
      setLocked(await getAppLock());
      if (!(await loadToken())) return setRoute("login");
      try {
        await loadAccount();
      } catch {
        setRoute("login");
      }
    })();
  }, [loadAccount]);

  useEffect(() => {
    const sub = AppState.addEventListener("change", async (state) => {
      if (state === "active") {
        setCovered(false);
      } else {
        setCovered(true);
        if (await getAppLock()) setLocked(true);
      }
    });
    return () => sub.remove();
  }, []);

  const unlock = async () => {
    const r = await LocalAuthentication.authenticateAsync({ promptMessage: "افتح سولف" });
    if (r.success) setLocked(false);
  };

  useEffect(() => {
    if (locked && !covered) unlock();
  }, [locked, covered]);

  let screen: ReactNode = null;
  if (route === "loading") {
    screen = <View style={s.center}><ActivityIndicator color={colors.primary} /></View>;
  } else if (route === "login") {
    screen = <Login onDone={() => loadAccount().catch(() => setRoute("login"))} />;
  } else if (route === "intro") {
    screen = <PrivacyIntro onDone={() => setRoute("setup")} />;
  } else if (route === "setup" || (route === "edit" && persona)) {
    screen = (
      <PersonaSetup
        existing={route === "edit" ? persona! : undefined}
        onCancel={route === "edit" ? () => setRoute("settings") : undefined}
        onDone={(p) => {
          setPersona(p);
          voiceReturn.current = route === "edit" ? "settings" : "chat";
          setRoute(route === "edit" ? "settings" : "voice");
        }}
      />
    );
  } else if (route === "voice" && persona) {
    const back = () => setRoute(voiceReturn.current);
    screen = (
      <VoiceUpload persona={persona} onSkip={back}
        onDone={() => { setPersona({ ...persona, has_voice: true }); back(); }} />
    );
  } else if (route === "chat" && persona) {
    screen = (
      <Chat persona={persona} settings={settings} onOpenSettings={() => setRoute("settings")}
        onCall={(eph) => { setCallEphemeral(eph); setRoute("call"); }} />
    );
  } else if (route === "call" && persona) {
    screen = <Call persona={persona} ephemeral={callEphemeral} onEnd={() => setRoute("chat")} />;
  } else if (route === "settings" && persona) {
    screen = (
      <Settings
        persona={persona}
        settings={settings}
        onSettings={setSettings}
        onEditPersona={() => setRoute("edit")}
        onVoice={() => { voiceReturn.current = "settings"; setRoute("voice"); }}
        onBack={() => setRoute("chat")}
        onLoggedOut={() => { setPersona(null); setRoute("login"); }}
      />
    );
  }

  return (
    <View style={{ flex: 1, backgroundColor: colors.bg }}>
      <StatusBar style="dark" />
      {screen}
      {locked || covered ? (
        <View style={[StyleSheet.absoluteFill, s.cover]}>
          <Text style={s.coverTitle}>سولف</Text>
          {locked && !covered ? <Button title="افتح بالبصمة" onPress={unlock} /> : null}
        </View>
      ) : null}
    </View>
  );
}

const s = StyleSheet.create({
  center: { flex: 1, alignItems: "center", justifyContent: "center" },
  cover: { backgroundColor: colors.bg, alignItems: "center", justifyContent: "center", padding: 40 },
  coverTitle: { fontSize: 34, fontWeight: "700", color: colors.primary, marginBottom: 20 },
});
