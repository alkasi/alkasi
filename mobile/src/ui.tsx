import { ReactNode } from "react";
import {
  ActivityIndicator,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  TextInputProps,
  View,
} from "react-native";
import { colors } from "./theme";

export function Screen({ children, scroll = true }: { children: ReactNode; scroll?: boolean }) {
  if (!scroll) return <View style={s.screen}>{children}</View>;
  return (
    <ScrollView style={{ backgroundColor: colors.bg }} contentContainerStyle={s.screen} keyboardShouldPersistTaps="handled">
      {children}
    </ScrollView>
  );
}

export function Title({ children }: { children: ReactNode }) {
  return <Text style={s.title}>{children}</Text>;
}

export function P({ children, muted }: { children: ReactNode; muted?: boolean }) {
  return <Text style={[s.p, muted && { color: colors.muted }]}>{children}</Text>;
}

export function Button({
  title,
  onPress,
  kind = "primary",
  loading,
  disabled,
}: {
  title: string;
  onPress: () => void;
  kind?: "primary" | "secondary" | "danger";
  loading?: boolean;
  disabled?: boolean;
}) {
  const bg = kind === "primary" ? colors.primary : kind === "danger" ? colors.danger : colors.card;
  const fg = kind === "secondary" ? colors.primary : colors.primaryText;
  return (
    <Pressable
      accessibilityRole="button"
      onPress={onPress}
      disabled={disabled || loading}
      style={({ pressed }) => [
        s.btn,
        { backgroundColor: bg, opacity: disabled ? 0.5 : pressed ? 0.8 : 1 },
        kind === "secondary" && { borderWidth: 1, borderColor: colors.border },
      ]}
    >
      {loading ? <ActivityIndicator color={fg} /> : <Text style={[s.btnText, { color: fg }]}>{title}</Text>}
    </Pressable>
  );
}

export function Field({ label, hint, ...props }: TextInputProps & { label: string; hint?: string }) {
  return (
    <View style={{ marginBottom: 14 }}>
      <Text style={s.label}>{label}</Text>
      <TextInput placeholderTextColor={colors.muted} style={[s.input, props.multiline && { minHeight: 90 }]} {...props} />
      {hint ? <Text style={s.hint}>{hint}</Text> : null}
    </View>
  );
}

export function Check({ label, value, onChange }: { label: string; value: boolean; onChange: (v: boolean) => void }) {
  return (
    <Pressable onPress={() => onChange(!value)} style={s.check} accessibilityRole="checkbox" accessibilityState={{ checked: value }}>
      <View style={[s.box, value && { backgroundColor: colors.primary, borderColor: colors.primary }]}>
        {value ? <Text style={{ color: "#fff", fontWeight: "700" }}>✓</Text> : null}
      </View>
      <Text style={[s.p, { flex: 1, marginBottom: 0 }]}>{label}</Text>
    </Pressable>
  );
}

export function ErrorText({ children }: { children: ReactNode }) {
  return children ? <Text style={{ color: colors.danger, marginBottom: 10 }}>{children}</Text> : null;
}

const s = StyleSheet.create({
  screen: { flexGrow: 1, padding: 22, paddingTop: 60, backgroundColor: colors.bg },
  title: { fontSize: 26, fontWeight: "700", color: colors.text, marginBottom: 12, textAlign: "left" },
  p: { fontSize: 16, lineHeight: 25, color: colors.text, marginBottom: 10, textAlign: "left" },
  btn: { borderRadius: 14, paddingVertical: 15, alignItems: "center", marginTop: 10 },
  btnText: { fontSize: 17, fontWeight: "600" },
  label: { fontSize: 15, fontWeight: "600", color: colors.text, marginBottom: 6, textAlign: "left" },
  hint: { fontSize: 13, color: colors.muted, marginTop: 4, textAlign: "left" },
  input: {
    backgroundColor: colors.card, borderWidth: 1, borderColor: colors.border, borderRadius: 12,
    padding: 12, fontSize: 16, color: colors.text, textAlign: "right",
  },
  check: { flexDirection: "row", alignItems: "flex-start", gap: 12, marginBottom: 12 },
  box: {
    width: 24, height: 24, borderRadius: 6, borderWidth: 2, borderColor: colors.muted,
    alignItems: "center", justifyContent: "center", marginTop: 1,
  },
});
