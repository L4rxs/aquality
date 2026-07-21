import { createBrowserRouter, RouterProvider } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AppLayout } from '@/components/layout/AppLayout';
import { DashboardView } from '@/features/dashboard/DashboardView';
import { EscenariosView } from '@/features/escenarios/EscenariosView';
import { InteligenciaView } from '@/features/inteligencia/InteligenciaView';
import { CalibracionView } from '@/features/calibracion/CalibracionView';
import { OperacionesView } from '@/features/operaciones/OperacionesView';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 60_000,
      retry: 2,
      refetchOnWindowFocus: false,
    },
  },
});

import { HubView } from '@/features/hub/HubView';
import { EditorView } from '@/features/editor/EditorView';
import { LoginView } from '@/features/auth/LoginView';

const router = createBrowserRouter([
  {
    path: '/login',
    element: <LoginView />,
  },
  {
    path: '/',
    element: <AppLayout />,
    children: [
      { index: true, element: <HubView /> },
      { path: 'hub', element: <HubView /> },
      { path: 'dashboard', element: <DashboardView /> },
      { path: 'escenarios', element: <EscenariosView /> },
      { path: 'inteligencia', element: <InteligenciaView /> },
      { path: 'calibracion', element: <CalibracionView /> },
      { path: 'operaciones', element: <OperacionesView /> },
      { path: 'editor', element: <EditorView /> },
    ],
  },
]);


function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  );
}

export default App;
