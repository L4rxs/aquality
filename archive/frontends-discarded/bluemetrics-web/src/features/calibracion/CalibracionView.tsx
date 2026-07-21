import { useState } from 'react';
import { useCalibraciones, useUploadCalibracionCsv } from '@/lib/api/hooks/useCalibraciones';
import { 
  Surface, Flex, Text, Stepper,
  Button, useToaster, Table
} from '@itwin/itwinui-react';
import { PageLayout } from '@itwin/itwinui-layouts-react';
import { Settings, Upload } from 'lucide-react';

export function CalibracionView() {
  const toaster = useToaster();
  const { data: calibraciones, isLoading } = useCalibraciones();
  const uploadMutation = useUploadCalibracionCsv();

  const [currentStep, setCurrentStep] = useState(0);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);

  const steps = [
    { name: 'Carga de CSV', description: 'Sube lecturas de campo' },
    { name: 'Validación', description: 'Verifica los datos' },
    { name: 'Calibración', description: 'Optimizador Genético' }
  ];

  const handleFileDrop = (files: File[]) => {
    if (files.length > 0) {
      const file = files[0];
      if (!file.name.endsWith('.csv')) {
        toaster.negative('Por favor, selecciona un archivo .csv');
        return;
      }
      setSelectedFile(file);
    }
  };

  const handleUploadClick = async () => {
    if (!selectedFile) return;
    
    try {
      await uploadMutation.mutateAsync(selectedFile);
      toaster.positive('Archivo enviado correctamente. Calibración en proceso.');
      setCurrentStep(2);
      setSelectedFile(null);
    } catch (error) {
      toaster.negative('Error al subir el archivo CSV.');
      console.error(error);
    }
  };

  const columns = [
    { Header: 'Fecha', accessor: 'fecha', Cell: ({ value }: any) => new Date(value).toLocaleDateString() },
    { Header: 'Período', accessor: 'periodo' },
    { Header: 'Nodos Ajustados', accessor: 'nodos_ajustados' },
    { Header: 'MAE Antes (mca)', accessor: 'mae_antes', Cell: ({ value }: any) => Number(value).toFixed(2) },
    { Header: 'MAE Después (mca)', accessor: 'mae_despues', Cell: ({ value }: any) => Number(value).toFixed(2) },
    { Header: 'Mejora MAE', accessor: 'mejora_mae', Cell: ({ value }: any) => <strong style={{color: '#10b981'}}>{value}</strong> },
    { Header: 'Estado', accessor: 'estado' },
  ];

  return (
    <PageLayout.Content padded>
      <PageLayout.TitleArea>
        <Text variant="headline">Centro de Calibración</Text>
        <Text variant="leading" style={{ color: 'var(--iui-color-text-muted)' }}>
          Asistente paso a paso para ajustar la demanda base de cada nodo minimizando el Error Absoluto Medio (MAE) usando el Optimizador Genético NSGA-II.
        </Text>
      </PageLayout.TitleArea>

      <PageLayout.ToolsArea
        left={
          <Flex gap="s" alignItems="center">
            <Settings size={16} />
            <Text variant="small" style={{ color: 'var(--iui-color-text-muted)' }}>
              Paso {currentStep + 1} de {steps.length}
            </Text>
          </Flex>
        }
        right={
          <Button styleType="high-visibility" disabled={!selectedFile} onClick={() => setCurrentStep(1)}>
            <Upload size={16} style={{ marginRight: '8px' }} /> Subir CSV
          </Button>
        }
      />

      <Surface elevation={1} style={{ padding: '24px', borderRadius: '8px' }}>
        <Stepper
          currentStep={currentStep}
          steps={steps}
          onStepClick={setCurrentStep}
          style={{ marginBottom: '32px' }}
        />

        {currentStep === 0 && (
          <Flex flexDirection="column" gap="m" alignItems="flex-start">
            <Text variant="subheading">Paso 1: Sube el CSV de lecturas en terreno</Text>
            <Text variant="body" style={{ color: 'var(--iui-color-text-muted)' }}>
              El archivo debe contener las siguientes columnas: <br/> 
              <code style={{ background: 'var(--iui-color-background-backdrop)', padding: '2px 8px', borderRadius: '4px' }}>conexion_id, periodo_mes, periodo_ano, consumo_m3</code>
            </Text>
            <div style={{ width: '100%', maxWidth: '600px', padding: '32px', border: '2px dashed var(--iui-color-border)', borderRadius: '8px', textAlign: 'center', background: 'var(--iui-color-background-backdrop)' }}>
              <input 
                type="file" 
                accept=".csv"
                onChange={(e) => {
                  const files = Array.from(e.target.files || []);
                  handleFileDrop(files);
                }}
                style={{ display: 'none' }}
                id="csv-upload"
              />
              <Upload size={32} color="var(--iui-color-text-muted)" style={{ marginBottom: '12px' }} />
              <br />
              <label htmlFor="csv-upload">
                <Button as="span" styleType="cta">
                  Seleccionar Archivo CSV
                </Button>
              </label>
              {selectedFile && (
                <Text variant="body" style={{ marginTop: '16px' }}>
                  Archivo seleccionado: <strong>{selectedFile.name}</strong> ({(selectedFile.size / 1024).toFixed(2)} KB)
                </Text>
              )}
            </div>
            <Button 
              styleType="high-visibility" 
              disabled={!selectedFile}
              onClick={() => setCurrentStep(1)}
            >
              Siguiente
            </Button>
          </Flex>
        )}

        {currentStep === 1 && (
          <Flex flexDirection="column" gap="m" alignItems="flex-start">
            <Text variant="subheading">Paso 2: Validación de Datos</Text>
            <Text variant="body" style={{ color: 'var(--iui-color-text-muted)' }}>
              El archivo <strong>{selectedFile?.name}</strong> ha pasado la validación preliminar del lado del cliente. 
              Si estás listo, envíalo al Optimizador Genético de BlueMetrics (Celery Backend) para encontrar el mejor ajuste.
            </Text>
            <Flex gap="m" style={{ marginTop: '16px' }}>
              <Button onClick={() => setCurrentStep(0)}>Atrás</Button>
              <Button 
                styleType="high-visibility"
                onClick={handleUploadClick}
                disabled={uploadMutation.isPending}
              >
                {uploadMutation.isPending ? 'Enviando y Procesando...' : 'Iniciar Calibración Automática'}
              </Button>
            </Flex>
          </Flex>
        )}

        {currentStep === 2 && (
          <Flex flexDirection="column" gap="m" alignItems="flex-start">
            <Text variant="subheading">Paso 3: Calibración en Proceso</Text>
            <Text variant="body" style={{ color: 'var(--iui-color-text-muted)' }}>
              El archivo CSV se ha subido correctamente al backend. La tarea asíncrona está encolada y el Optimizador Genético de NSGA-II está trabajando para minimizar las discrepancias hidráulicas.
            </Text>
            <Button onClick={() => { setCurrentStep(0); setSelectedFile(null); }}>
              Volver al Inicio
            </Button>
          </Flex>
        )}
      </Surface>

      <Text variant="title" style={{ marginTop: '32px', marginBottom: '16px' }}>Historial de Calibraciones (MAE antes/después)</Text>
      
      <Surface elevation={1} style={{ borderRadius: '8px', overflow: 'hidden' }}>
        {isLoading ? (
          <div style={{ padding: '24px' }}><Text>Cargando historial...</Text></div>
        ) : calibraciones && calibraciones.length > 0 ? (
          <Table
            data={calibraciones as any[]}
            columns={columns}
            emptyTableContent="No hay calibraciones."
          />
        ) : (
          <div style={{ padding: '24px' }}>
            <Text style={{ color: 'var(--iui-color-text-muted)' }}>Sin calibraciones ejecutadas aún.</Text>
          </div>
        )}
      </Surface>
    </PageLayout.Content>
  );
}
