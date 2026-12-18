/**
 * كاشف كلام بسيط على الجهاز (Voice Activity Detection).
 * يحدد متى يبدأ المستخدم الكلام ومتى يسكت، حتى لا يُرسل أي صوت للخادم
 * إلا أثناء الكلام الفعلي — الصمت والأصوات المحيطة ما تطلع من الجوال.
 */

export type VadEvent =
  | { type: "speech_start"; preroll: ArrayBuffer[] }
  | { type: "audio"; data: ArrayBuffer }
  | { type: "speech_end" };

export type VadOptions = {
  /** عتبة مستوى الصوت (٠-١) لما يكون الطرف الثاني ساكت */
  threshold: number;
  /** عتبة أعلى أثناء كلام الشخصية — حتى لا يعتبر صوت السماعة مقاطعة */
  bargeInThreshold: number;
  /** كم مللي ثانية من الصوت المتواصل لاعتباره كلاماً */
  startMs: number;
  /** كم مللي ثانية سكوت لاعتبار الجملة انتهت */
  endSilenceMs: number;
  /** صوت قبل بداية الكلام يُرسل معه حتى لا تنقطع أول الكلمة */
  prerollMs: number;
};

export const DEFAULT_VAD: VadOptions = {
  threshold: 0.02,
  bargeInThreshold: 0.09,
  startMs: 120,
  endSilenceMs: 800,
  prerollMs: 300,
};

export function rms(buf: ArrayBuffer): number {
  const s = new Int16Array(buf);
  if (!s.length) return 0;
  let sum = 0;
  for (let i = 0; i < s.length; i++) sum += s[i] * s[i];
  return Math.sqrt(sum / s.length) / 32768;
}

export class Vad {
  private speaking = false;
  private loudMs = 0;
  private silentMs = 0;
  private preroll: { buf: ArrayBuffer; ms: number }[] = [];

  constructor(private opts: VadOptions = DEFAULT_VAD) {}

  get isSpeaking() {
    return this.speaking;
  }

  reset() {
    this.speaking = false;
    this.loudMs = 0;
    this.silentMs = 0;
    this.preroll = [];
  }

  /** يعالج دفعة صوت PCM int16 ويعيد الأحداث الناتجة */
  push(buf: ArrayBuffer, sampleRate: number, otherSideTalking: boolean): VadEvent[] {
    const ms = (new Int16Array(buf).length / sampleRate) * 1000;
    const level = rms(buf);
    const threshold = otherSideTalking ? this.opts.bargeInThreshold : this.opts.threshold;
    const loud = level >= threshold;
    const events: VadEvent[] = [];

    if (!this.speaking) {
      this.preroll.push({ buf, ms });
      let total = this.preroll.reduce((a, p) => a + p.ms, 0);
      while (total > this.opts.prerollMs && this.preroll.length > 1) {
        total -= this.preroll.shift()!.ms;
      }
      this.loudMs = loud ? this.loudMs + ms : 0;
      if (this.loudMs >= this.opts.startMs) {
        this.speaking = true;
        this.silentMs = 0;
        events.push({ type: "speech_start", preroll: this.preroll.map((p) => p.buf) });
        this.preroll = [];
      }
      return events;
    }

    events.push({ type: "audio", data: buf });
    this.silentMs = loud ? 0 : this.silentMs + ms;
    if (this.silentMs >= this.opts.endSilenceMs) {
      events.push({ type: "speech_end" });
      this.reset();
    }
    return events;
  }
}
