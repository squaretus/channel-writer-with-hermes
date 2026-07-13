import "./globals.css";

import type { Metadata } from "next";
import { Inter, JetBrains_Mono, Space_Grotesk } from "next/font/google";

import { Sidebar } from "@/components/Sidebar";
import { ConfirmHost } from "@/components/ui/ConfirmHost";
import { Toaster } from "@/components/ui/Toaster";

const inter = Inter({ subsets: ["latin", "cyrillic"], variable: "--font-inter", display: "swap" });
const grotesk = Space_Grotesk({ subsets: ["latin"], variable: "--font-space-grotesk", display: "swap" });
const mono = JetBrains_Mono({ subsets: ["latin"], variable: "--font-jetbrains", display: "swap" });

export const metadata: Metadata = {
  title: "telegram-channel · desk",
  description: "Автономный контент-менеджер — пульт",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="ru" className={`${inter.variable} ${grotesk.variable} ${mono.variable}`}>
      <body>
        <div className="flex min-h-dvh">
          <Sidebar />
          <main className="min-w-0 flex-1 px-5 md:px-8 py-6">{children}</main>
        </div>
        <Toaster />
        <ConfirmHost />
      </body>
    </html>
  );
}
