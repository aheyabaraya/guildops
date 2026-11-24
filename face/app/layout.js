import "./globals.css";

export const metadata = {
  title: "GuildOps",
};

export default function RootLayout({ children }) {
  return (
    <html lang="ko">
      <body>{children}</body>
    </html>
  );
}
