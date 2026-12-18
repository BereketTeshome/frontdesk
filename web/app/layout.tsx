import type { ReactNode } from "react";

export const metadata = {
  title: "Frontdesk",
  description: "Inbound enquiry agent for small service businesses",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
