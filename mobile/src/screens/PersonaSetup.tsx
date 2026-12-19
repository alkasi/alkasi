import { useEffect, useState } from "react";
import { api, Persona, Profile } from "../api";
import { Button, Check, ErrorText, Field, P, Screen, Title } from "../ui";

const lines = (t: string) => t.split("\n").map((x) => x.trim()).filter(Boolean);

export default function PersonaSetup({ existing, onDone, onCancel }: {
  existing?: Persona;
  onDone: (p: Persona) => void;
  onCancel?: () => void;
}) {
  const p = existing?.profile;
  const [name, setName] = useState(p?.name ?? "");
  const [relationship, setRelationship] = useState(p?.relationship ?? "");
  const [userName, setUserName] = useState(p?.user_name ?? "");
  const [calledAs, setCalledAs] = useState(p?.user_called_as ?? "");
  const [traits, setTraits] = useState(p?.traits.join("\n") ?? "");
  const [phrases, setPhrases] = useState(p?.catchphrases.join("\n") ?? "");
  const [memories, setMemories] = useState(p?.memories.join("\n") ?? "");
  const [consent, setConsent] = useState<{ version: string; statements: string[] } | null>(null);
  const [checked, setChecked] = useState<boolean[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (existing) return;
    api("/personas/consent").then((c) => {
      setConsent(c);
      setChecked(c.statements.map(() => false));
    });
  }, [existing]);

  const allConsented = existing ? true : checked.length > 0 && checked.every(Boolean);

  const save = async () => {
    setBusy(true);
    setError("");
    const profile: Profile = {
      name, relationship, user_name: userName, user_called_as: calledAs, dialect: "سعودية",
      traits: lines(traits), catchphrases: lines(phrases), memories: lines(memories),
    };
    try {
      const out = existing
        ? await api<Persona>(`/personas/${existing.id}`, { method: "PUT", json: profile })
        : await api<Persona>("/personas", {
            method: "POST",
            json: { profile, consent_version: consent?.version, consent_accepted: allConsented },
          });
      onDone(out);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Screen>
      <Title>{existing ? "تعديل الشخصية" : "عرّفنا عليه"}</Title>
      <P muted>كل اللي تكتبه هنا ينحفظ مشفّر، وتقدر تعدّله أو تحذفه بأي وقت.</P>
      <Field label="الاسم أو اللقب" placeholder="مثلاً: أبو فهد" value={name} onChangeText={setName} />
      <Field label="وش يكون لك؟" placeholder="أبوي، أمي، جدي…" value={relationship} onChangeText={setRelationship} />
      <Field label="وش كان يناديك؟" placeholder="مثلاً: يا بعد عمري" value={calledAs} onChangeText={setCalledAs} />
      <Field label="اسمك (اختياري)" value={userName} onChangeText={setUserName} />
      <Field label="صفاته" hint="كل صفة في سطر" multiline value={traits} onChangeText={setTraits}
        placeholder={"حنون\nيحب المزح"} />
      <Field label="عبارات كان يرددها" hint="كل عبارة في سطر" multiline value={phrases} onChangeText={setPhrases}
        placeholder={"توكل على الله\nما عليك زود"} />
      <Field label="ذكريات بينكم" hint="كل ذكرى في سطر — هي اللي تخلي السوالف قريبة منه" multiline
        value={memories} onChangeText={setMemories} placeholder="كان ياخذني البر كل شتاء" />

      {!existing && consent ? (
        <>
          <Title>إقرار</Title>
          {consent.statements.map((st, i) => (
            <Check key={st} label={st} value={checked[i]}
              onChange={(v) => setChecked((c) => c.map((x, j) => (j === i ? v : x)))} />
          ))}
        </>
      ) : null}

      <ErrorText>{error}</ErrorText>
      <Button title="حفظ" onPress={save} loading={busy} disabled={!name || !relationship || !allConsented} />
      {onCancel ? <Button title="رجوع" kind="secondary" onPress={onCancel} /> : null}
    </Screen>
  );
}
