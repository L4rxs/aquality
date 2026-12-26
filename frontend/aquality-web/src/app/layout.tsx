// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import type { Metadata } from "next";
import { Atkinson_Hyperlegible_Next, Atkinson_Hyperlegible_Mono } from "next/font/google";
import "../styles/globals.css";
import { TooltipProvider } from "@/components/ui/tooltip";
import { ThemeProvider } from "@/components/ThemeProvider";
import QueryProvider from "@/components/QueryProvider";
import MotionProvider from "@/components/MotionProvider";
import { Toaster } from "@/components/ui/sonner";

// Atkinson Hyperlegible: designed to be read from a distance on control room monitors.
const atkinson = Atkinson_Hyperlegible_Next({
  variable: "--font-atkinson",
  subsets: ["latin"],
});

// Monospaced only for asset identifiers and coordinates.
const atkinsonMono = Atkinson_Hyperlegible_Mono({
  variable: "--font-atkinson-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "AQUALITY Platform",
  description: "Gemelo digital hidráulico para redes de acueducto",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="es"
      className={`${atkinson.variable} ${atkinsonMono.variable} font-sans antialiased dark`}
      style={{ colorScheme: "dark" }}
      suppressHydrationWarning
    >
      <body>
        <ThemeProvider defaultTheme="dark" storageKey="aq-theme">
          <QueryProvider>
            <MotionProvider>
              <TooltipProvider>
                {children}
              </TooltipProvider>
              {/* F24b: the confirmations (toast) were not visible because no Toaster was mounted */}
              <Toaster position="bottom-right" offset={40} />
            </MotionProvider>
          </QueryProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
