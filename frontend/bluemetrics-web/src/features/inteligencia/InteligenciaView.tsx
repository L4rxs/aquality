import { useAnomalias } from '@/lib/api/hooks/useInteligencia';
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { Brain, AlertTriangle } from 'lucide-react';

export function InteligenciaView() {
  const { data: anomalias, isLoading, error } = useAnomalias();

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="flex items-center gap-3">
        <Brain className="h-8 w-8 text-primary" />
        <h1 className="text-2xl font-bold">Inteligencia Predictiva</h1>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <AlertTriangle className="h-5 w-5" />
            Anomalías Detectadas (STUMPY + Isolation Forest)
          </CardTitle>
        </CardHeader>
        <CardContent>
          {isLoading ? (
            <p className="text-muted-foreground">Cargando anomalías...</p>
          ) : error ? (
            <p className="text-red-500">Error cargando anomalías</p>
          ) : anomalias && anomalias.length > 0 ? (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Nodo</TableHead>
                  <TableHead>Tipo</TableHead>
                  <TableHead>Severidad</TableHead>
                  <TableHead>Score</TableHead>
                  <TableHead>Detectada</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {anomalias.map((a) => (
                  <TableRow key={a.id}>
                    <TableCell className="font-mono">{a.nodo_id}</TableCell>
                    <TableCell>{a.tipo}</TableCell>
                    <TableCell>
                      <span className={`px-2 py-1 rounded text-xs ${
                        a.severidad === 'alta' ? 'bg-red-500/20 text-red-300' :
                        a.severidad === 'media' ? 'bg-yellow-500/20 text-yellow-300' :
                        'bg-blue-500/20 text-blue-300'
                      }`}>
                        {a.severidad}
                      </span>
                    </TableCell>
                    <TableCell>{a.score.toFixed(3)}</TableCell>
                    <TableCell>{new Date(a.detectada_en).toLocaleString('es-CO')}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          ) : (
            <p className="text-muted-foreground">Sin anomalías detectadas ✓</p>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Predicción de Demanda 24h (N-HiTS)</CardTitle>
        </CardHeader>
        <CardContent>
          <p className="text-muted-foreground">
            Gráfico de series de tiempo con Recharts — implementar en Fase 8.5.x
          </p>
        </CardContent>
      </Card>
    </div>
  );
}
