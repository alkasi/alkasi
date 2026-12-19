import { useState } from "react";
import { api, saveToken } from "../api";
import { Button, ErrorText, Field, P, Screen, Title } from "../ui";

export default function Login({ onDone }: { onDone: (isNew: boolean) => void }) {
  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const run = async (fn: () => Promise<void>) => {
    setBusy(true);
    setError("");
    try {
      await fn();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const send = () => run(async () => {
    await api("/auth/otp/request", { method: "POST", json: { phone } });
    setSent(true);
  });

  const verify = () => run(async () => {
    const r = await api<{ token: string; is_new: boolean }>("/auth/otp/verify", { method: "POST", json: { phone, code } });
    await saveToken(r.token);
    onDone(r.is_new);
  });

  return (
    <Screen>
      <Title>سولف مع من تحب</Title>
      <P muted>
        ندخلك برقم جوالك فقط، بدون اسم ولا إيميل. ما نخزّن رقمك نفسه، نخزّن بصمة مشفّرة منه
        نتعرّف بها عليك.
      </P>
      <Field label="رقم الجوال" placeholder="05xxxxxxxx" keyboardType="phone-pad" value={phone} onChangeText={setPhone} editable={!sent} />
      {sent ? (
        <Field label="رمز التحقق" placeholder="٦ أرقام" keyboardType="number-pad" value={code} onChangeText={setCode}
          textContentType="oneTimeCode" autoComplete="sms-otp" maxLength={6} />
      ) : null}
      <ErrorText>{error}</ErrorText>
      {sent ? (
        <>
          <Button title="دخول" onPress={verify} loading={busy} disabled={code.length < 6} />
          <Button title="تغيير الرقم" kind="secondary" onPress={() => { setSent(false); setCode(""); }} />
        </>
      ) : (
        <Button title="أرسل الرمز" onPress={send} loading={busy} disabled={phone.length < 9} />
      )}
    </Screen>
  );
}
