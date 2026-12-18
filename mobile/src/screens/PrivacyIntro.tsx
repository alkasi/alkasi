import { StyleSheet, Text, View } from "react-native";
import { colors } from "../theme";
import { Button, P, Screen, Title } from "../ui";

const POINTS: [string, string][] = [
  ["🔒", "محادثاتك وذكرياتك مشفّرة بمفتاح خاص فيك. حتى فريقنا ما يقدر يقرأها."],
  ["🙈", "ما فيه إعلانات، وما نبيع بياناتك، وما نستخدم كلامك لتدريب أي نموذج."],
  ["🎙️", "التسجيلات الصوتية ما تنحفظ عندنا. تنرسل للاستنساخ مباشرة وبعدها تنحذف."],
  ["🤖", "عشان يطلع الرد، كلامك يمر على مزود الذكاء الاصطناعي (Anthropic)، وهو ما يستخدمه للتدريب."],
  ["🗑️", "تقدر تحذف أي محادثة أو حسابك كامل في أي وقت، والحذف نهائي فعلاً."],
  ["📞", "في المكالمة، صوتك ينرسل بس وأنت تتكلم، ويتحول لنص وينحذف فوراً. ما نسجّل المكالمات."],
  ["👻", "فيه وضع «بدون حفظ»: تسولف والمحادثة ما تنحفظ أبداً."],
  ["⏳", "المحادثات تنحذف تلقائياً بعد ٩٠ يوم، وتقدر تغيّر المدة من الإعدادات."],
];

export default function PrivacyIntro({ onDone }: { onDone: () => void }) {
  return (
    <Screen>
      <Title>خصوصيتك أولاً</Title>
      <P muted>قبل ما نبدأ، هذا اللي نسويه ببياناتك، بدون كلام قانوني:</P>
      {POINTS.map(([icon, text]) => (
        <View key={text} style={s.row}>
          <Text style={s.icon}>{icon}</Text>
          <Text style={s.text}>{text}</Text>
        </View>
      ))}
      <Button title="فهمت، نكمل" onPress={onDone} />
    </Screen>
  );
}

const s = StyleSheet.create({
  row: { flexDirection: "row", gap: 12, backgroundColor: colors.card, borderRadius: 12, padding: 14, marginBottom: 10 },
  icon: { fontSize: 22 },
  text: { flex: 1, fontSize: 15, lineHeight: 23, color: colors.text, textAlign: "left" },
});
