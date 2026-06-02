import type { Metadata } from "next";
import "../styles/globals.css";
import { TooltipProvider } from "@/components/ui/tooltip";
import { ThemeProvider } from "@/components/ThemeProvider";
import Blue360Shell from "@/components/layout/Blue360Shell";
import QueryProvider from "@/components/QueryProvider";

// Variables CSS genéricas para evitar fallos de conexión a Google Fonts
const interVariable = "font-sans";
const jetbrainsMonoVariable = "font-mono";

export const metadata: Metadata = {
  title: "Blue360 Platform",
  description: "Gemelo Digital Hidráulico - BlueMetrics",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="es"
      className={`${interVariable} ${jetbrainsMonoVariable} dark`}
      style={{ colorScheme: "dark" }}
      suppressHydrationWarning
    >
      <body>
        <ThemeProvider defaultTheme="dark" storageKey="blue360-theme">
          <QueryProvider>
            <TooltipProvider>
              <Blue360Shell>{children}</Blue360Shell>
            </TooltipProvider>
          </QueryProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
