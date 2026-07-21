import { useAlertas } from '@/lib/api/hooks/useAlertas';
import { Surface, Flex, Text, Table, Button } from '@itwin/itwinui-react';
import { PageLayout } from '@itwin/itwinui-layouts-react';
import { AlertCircle, MapPin, Download, FileText } from 'lucide-react';
import jsPDF from 'jspdf';
import autoTable from 'jspdf-autotable';

export function OperacionesView() {
  const { data: alertas, isLoading, error } = useAlertas();

  const handleExportCSV = () => {
    if (!alertas || alertas.length === 0) return;
    const headers = ['Tipo', 'Nodo', 'Severidad', 'Descripción', 'Fecha'];
    const rows = alertas.map(a => [
      a.tipo,
      a.nodo_id ?? '—',
      a.severidad,
      `"${a.descripcion?.replace(/"/g, '""')}"`,
      new Date(a.creada_en).toLocaleString('es-CO')
    ]);
    const csvContent = [headers.join(','), ...rows.map(r => r.join(','))].join('\n');
    const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
    const link = document.createElement('a');
    link.href = URL.createObjectURL(blob);
    link.download = `Operaciones_Alertas_${new Date().getTime()}.csv`;
    link.click();
  };

  const handleExportPDF = () => {
    if (!alertas || alertas.length === 0) return;
    const doc = new jsPDF();
    doc.text('Reporte de Operaciones y Alertas - BlueMetrics', 14, 15);
    
    const tableData = alertas.map(a => [
      a.tipo,
      a.nodo_id ?? '—',
      a.severidad,
      a.descripcion,
      new Date(a.creada_en).toLocaleString('es-CO')
    ]);

    autoTable(doc, {
      head: [['Tipo', 'Nodo', 'Severidad', 'Descripción', 'Fecha']],
      body: tableData,
      startY: 20,
      styles: { fontSize: 8 },
      headStyles: { fillColor: [0, 95, 115] }
    });
    
    doc.save(`Operaciones_Alertas_${new Date().getTime()}.pdf`);
  };

  const columns = [
    { Header: 'Tipo', accessor: 'tipo', Cell: ({ value }: any) => <code style={{ fontFamily: 'monospace', fontSize: '0.8rem' }}>{value}</code> },
    { Header: 'Nodo', accessor: 'nodo_id', Cell: ({ value }: any) => value ?? '—' },
    { 
      Header: 'Severidad', 
      accessor: 'severidad', 
      Cell: ({ value }: any) => {
        const color = value === 'critica' ? '#dc2626' : value === 'alta' ? '#ef4444' : value === 'media' ? '#f59e0b' : '#3b82f6';
        return (
          <span style={{ 
            padding: '2px 10px', borderRadius: '12px', fontSize: '0.75rem', fontWeight: 600,
            background: `${color}18`, color 
          }}>
            {value}
          </span>
        );
      }
    },
    { Header: 'Descripción', accessor: 'descripcion' },
    { Header: 'Creada', accessor: 'creada_en', Cell: ({ value }: any) => new Date(value).toLocaleString('es-CO') },
  ];

  return (
    <PageLayout.Content padded>
      <PageLayout.TitleArea>
        <Text variant="headline">Operaciones y Alertas</Text>
        <Text variant="leading" style={{ color: 'var(--iui-color-text-muted)' }}>
          Centro de monitoreo operacional con alertas en tiempo real del sistema hidráulico.
        </Text>
      </PageLayout.TitleArea>

      <PageLayout.ToolsArea
        left={
          <Flex gap="s" alignItems="center">
            <AlertCircle size={16} />
            <Text variant="small" style={{ color: 'var(--iui-color-text-muted)' }}>
              {alertas ? `${alertas.length} alertas registradas` : 'Cargando...'}
            </Text>
          </Flex>
        }
        right={
          <Flex gap="s">
            <Button startIcon={<FileText size={16} />} onClick={handleExportCSV} disabled={!alertas || alertas.length === 0}>
              Exportar CSV
            </Button>
            <Button styleType="cta" startIcon={<Download size={16} />} onClick={handleExportPDF} disabled={!alertas || alertas.length === 0}>
              Exportar PDF
            </Button>
          </Flex>
        }
      />

      <Surface elevation={1} style={{ borderRadius: '8px', overflow: 'hidden' }}>
        <div style={{ padding: '16px 24px', borderBottom: '1px solid var(--iui-color-border)' }}>
          <Flex alignItems="center" gap="s">
            <MapPin size={18} color="#ef4444" />
            <Text variant="subheading">Alertas Activas del Sistema</Text>
          </Flex>
        </div>
        {isLoading ? (
          <div style={{ padding: '24px' }}><Text style={{ color: 'var(--iui-color-text-muted)' }}>Cargando alertas...</Text></div>
        ) : error ? (
          <div style={{ padding: '24px' }}><Text style={{ color: '#ef4444' }}>Error cargando alertas</Text></div>
        ) : alertas && alertas.length > 0 ? (
          <Table
            data={alertas as any[]}
            columns={columns}
            emptyTableContent="Sin alertas."
          />
        ) : (
          <div style={{ padding: '24px' }}>
            <Text style={{ color: 'var(--iui-color-text-muted)' }}>Sin alertas activas ✓</Text>
          </div>
        )}
      </Surface>
    </PageLayout.Content>
  );
}
