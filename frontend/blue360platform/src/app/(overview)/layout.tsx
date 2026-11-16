export default function OverviewLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return <div className="h-screen w-screen overflow-hidden bg-surface-base">{children}</div>;
}
