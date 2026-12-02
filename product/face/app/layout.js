import "./pretendard.css";
import "./globals.css";

export const metadata = {
  title: "GuildOps",
};

// The theme follows the system setting (D110): light unless the system asks for dark.
// themeColor paints the mobile browser bar to match --bg in each scheme.
export const viewport = {
  width: "device-width",
  initialScale: 1,
  colorScheme: "light dark",
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#F6F7F9" },
    { media: "(prefers-color-scheme: dark)", color: "#14161A" },
  ],
};

export default function RootLayout({ children }) {
  return (
    <html lang="ko">
      <body>{children}</body>
    </html>
  );
}
