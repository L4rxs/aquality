import { useEscenarios } from '@/lib/api/hooks/useEscenarios';
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { FlaskConical } from 'lucide-react';

export function EscenariosView() {
  const { data: escenarios, isLoading, error } = useEscenarios();

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="flex items-center gap-3">
        <FlaskConical className="h-8 w-8 text-primary" />
        <h1 className="text-2xl font-bold">Escenarios What-If</h1>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Historial de Escenarios</CardTitle>
        </CardHeader>
        <CardContent>
          {isLoading ? (
            <p className="text-muted-foreground">Cargando escenarios...</p>
          ) : error ? (
            <p className="text-red-500">Error cargando escenarios</p>
          ) : escenarios && escenarios.length > 0 ? (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>ID</TableHead>
                  <TableHead>Nombre</TableHead>
                  <TableHead>Estado</TableHead>
                  <TableHead>Creado</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {escenarios.map((esc) => (
                  <TableRow key={esc.id}>
                    <TableCell>{esc.id}</TableCell>
                    <TableCell>{esc.nombre}</TableCell>
                    <TableCell>
                      <span className={`px-2 py-1 rounded text-xs ${
                        esc.estado === 'completado' ? 'bg-green-500/20 text-green-300' :
                        esc.estado === 'simulando' ? 'bg-blue-500/20 text-blue-300' :
                        esc.estado === 'error' ? 'bg-red-500/20 text-red-300' :
                        'bg-gray-500/20 text-gray-300'
                      }`}>
                        {esc.estado}
                      </span>
                    </TableCell>
                    <TableCell>{new Date(esc.creado_en).toLocaleDateString('es-CO')}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          ) : (
            <p className="text-muted-foreground">No hay escenarios creados</p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
