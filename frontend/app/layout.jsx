import "./globals.css";
import { Almarai, Fira_Code, Fira_Sans } from "next/font/google";
import { I18nProvider } from "@/lib/i18n";

// Fontlar derleme sırasında indirilip uygulamayla birlikte sunulur (CSP: font-src 'self')
const sans = Fira_Sans({ subsets: ["latin", "latin-ext"], weight: ["400", "500", "600", "700"], variable: "--font-sans", display: "swap" });
const mono = Fira_Code({ subsets: ["latin"], weight: ["400", "500", "600"], variable: "--font-mono", display: "swap" });
const arabic = Almarai({ subsets: ["arabic"], weight: ["400", "700", "800"], variable: "--font-ar", display: "swap" });

export const metadata = {
  title: "Akıllı Lojistik & Finans Platformu",
  description: "Lojistik, ticaret ve finansal analiz yönetim platformu",
};

export const viewport = { width: "device-width", initialScale: 1, themeColor: "#0B1A33" };

export default function RootLayout({ children }) {
  return (
    <html lang="tr" dir="ltr" className={`${sans.variable} ${mono.variable} ${arabic.variable}`}>
      <body>
        <I18nProvider>{children}</I18nProvider>
      </body>
    </html>
  );
}
