import Blue360Shell from "@/components/layout/Blue360Shell";
import AuthGuard from "@/components/auth/AuthGuard";

export default function PlatformLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <AuthGuard>
      <Blue360Shell>{children}</Blue360Shell>
    </AuthGuard>
  );
}
