import { useAlertas } from '@/lib/api/hooks/useAlertas';
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { AlertCircle, MapPin } from 'lucide-react';

export function OperacionesView() {
  const { data: alertas, isLoading, error } = useAlertas();

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="flex items-center gap-3">
        <AlertCircle className="h-8 w-8 text-primary" />
        <h1 className="text-2xl font-bold">Operaciones y Alertas</h1>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <MapPin className="h-5 w-5" />
            Alertas Activas del Sistema
          </CardTitle>
        </CardHeader>
        <CardContent>
          {isLoading ? (
            <p className="text-muted-foreground">Cargando alertas...</p>
          ) : error ? (
            <p className="text-red-500">Error cargando alertas</p>
          ) : alertas && alertas.length > 0 ? (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Tipo</TableHead>
                  <TableHead>Nodo</TableHead>
                  <TableHead>Severidad</TableHead>
                  <TableHead>Descripción</TableHead>
                  <TableHead>Creada</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {alertas.map((a) => (
                  <TableRow key={a.id}>
                    <TableCell className="font-mono text-xs">{a.tipo}</TableCell>
                    <TableCell>{a.nodo_id ?? '—'}</TableCell>
                    <TableCell>
                      <span className={`px-2 py-1 rounded text-xs ${
                        a.severidad === 'critica' ? 'bg-red-600/30 text-red-200' :
                        a.severidad === 'alta' ? 'bg-red-500/20 text-red-300' :
                        a.severidad === 'media' ? 'bg-yellow-500/20 text-yellow-300' :
                        'bg-blue-500/20 text-blue-300'
                      }`}>
                        {a.severidad}
                      </span>
                    </TableCell>
                    <TableCell className="max-w-md truncate">{a.descripcion}</TableCell>
                    <TableCell>{new Date(a.creada_en).toLocaleString('es-CO')}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          ) : (
            <p className="text-muted-foreground">Sin alertas activas ✓</p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
