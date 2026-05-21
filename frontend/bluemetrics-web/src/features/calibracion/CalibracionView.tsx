import { useCalibraciones } from '@/lib/api/hooks/useCalibraciones';
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { Settings, TrendingDown } from 'lucide-react';

export function CalibracionView() {
  const { data: calibraciones, isLoading, error } = useCalibraciones();

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="flex items-center gap-3">
        <Settings className="h-8 w-8 text-primary" />
        <h1 className="text-2xl font-bold">Calibración Hidráulica</h1>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <TrendingDown className="h-5 w-5" />
            Historial de Calibraciones (MAE antes/después)
          </CardTitle>
        </CardHeader>
        <CardContent>
          {isLoading ? (
            <p className="text-muted-foreground">Cargando historial...</p>
          ) : error ? (
            <p className="text-red-500">Error cargando calibraciones</p>
          ) : calibraciones && calibraciones.length > 0 ? (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Fecha</TableHead>
                  <TableHead>Período</TableHead>
                  <TableHead>Nodos</TableHead>
                  <TableHead>MAE Antes</TableHead>
                  <TableHead>MAE Después</TableHead>
                  <TableHead>Estado</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {calibraciones.map((c) => (
                  <TableRow key={c.id}>
                    <TableCell>{new Date(c.ejecutada_en).toLocaleDateString('es-CO')}</TableCell>
                    <TableCell>{c.periodo_mes}/{c.periodo_anio}</TableCell>
                    <TableCell>{c.nodos_ajustados}</TableCell>
                    <TableCell>{Number(c.mae_antes).toFixed(2)} mca</TableCell>
                    <TableCell className={Number(c.mae_despues) < Number(c.mae_antes) ? 'text-green-500' : 'text-red-500'}>
                      {Number(c.mae_despues).toFixed(2)} mca
                    </TableCell>
                    <TableCell>
                      <span className={`px-2 py-1 rounded text-xs ${
                        c.estado === 'exitosa' ? 'bg-green-500/20 text-green-300' :
                        c.estado === 'sospechosa' ? 'bg-yellow-500/20 text-yellow-300' :
                        'bg-red-500/20 text-red-300'
                      }`}>
                        {c.estado}
                      </span>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          ) : (
            <p className="text-muted-foreground">Sin calibraciones ejecutadas aún</p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
