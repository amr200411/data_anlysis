"use client";
import { useI18n } from "@/lib/i18n";

export default function LangSwitch() {
  const { lang, setLang } = useI18n();
  return (
    <div className="seg" role="group" aria-label="Dil / اللغة">
      <button type="button" aria-pressed={lang === "tr"} onClick={() => setLang("tr")} lang="tr">TR</button>
      <button type="button" aria-pressed={lang === "ar"} onClick={() => setLang("ar")} lang="ar">عربي</button>
    </div>
  );
}
