import Blue360Shell from "@/components/layout/Blue360Shell";

export default function PlatformLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return <Blue360Shell>{children}</Blue360Shell>;
}
