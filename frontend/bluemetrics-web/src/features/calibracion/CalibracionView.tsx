import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card';

export function CalibracionView() {
  return (
    <div className="container mx-auto p-6">
      <Card>
        <CardHeader><CardTitle>Calibración Hidráulica (Spoke)</CardTitle></CardHeader>
        <CardContent>
          <p className="text-muted-foreground">Módulo en construcción — Fase 8.5c</p>
        </CardContent>
      </Card>
    </div>
  );
}
