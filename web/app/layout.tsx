import type { ReactNode } from "react";
import "./globals.css";

export const metadata = {
  title: "Frontdesk — review queue",
  description:
    "Human review for an inbound enquiry agent: every verdict, draft and citation, with the failures left in.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en-GB">
      <body>{children}</body>
    </html>
  );
}
