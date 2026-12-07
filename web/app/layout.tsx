import "@livekit/components-styles";
import "./globals.css";
import type { Metadata } from "next";
import type { ReactNode } from "react";
import Nav from "./Nav";

export const metadata: Metadata = { title: "Voice helpdesk" };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <Nav />
        {children}
      </body>
    </html>
  );
}
