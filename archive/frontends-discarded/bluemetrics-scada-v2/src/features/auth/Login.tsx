import { useState } from 'react';
import axios from 'axios';

const API_BASE_URL = import.meta.env.VITE_API_URL || '';

export function Login() {
  const [username, setUsername] = useState('admin');
  const [password, setPassword] = useState('CambiaEstaContrasena2025!');
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);

    try {
      const params = new URLSearchParams();
      params.append('username', username);
      params.append('password', password);

      await axios.post(`${API_BASE_URL}/api/v1/auth/login`, params, {
        headers: {
          'Content-Type': 'application/x-www-form-urlencoded',
        },
        withCredentials: true, // Esto asegura que guardemos la cookie httpOnly
      });

      // Recargar a la raíz una vez autenticado
      window.location.href = '/';
    } catch (err) {
      if (axios.isAxiosError(err) && err.response?.status === 401) {
        setError('Credenciales incorrectas');
      } else {
        setError('Error conectando al servidor');
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex items-center justify-center min-h-screen bg-bg-base font-sans">
      <div className="flex flex-col items-center w-full max-w-[400px] p-8 bg-bg-surface rounded-lg border border-border-default shadow-xl">
        <h1 className="text-2xl font-bold text-text-primary mb-2">
          HMI SCADA
        </h1>
        <p className="text-sm text-text-muted mb-6">
          Inicia sesión para acceder al sistema
        </p>

        <form onSubmit={handleLogin} className="flex flex-col w-full gap-4">
          <div className="flex flex-col gap-1.5">
            <label className="text-xs font-semibold text-text-muted uppercase tracking-wider">
              Usuario
            </label>
            <input
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="px-3 py-2.5 rounded-md border border-border-default bg-bg-base text-text-primary text-sm outline-none focus:border-cyan-400 transition-colors"
              required
            />
          </div>

          <div className="flex flex-col gap-1.5">
            <label className="text-xs font-semibold text-text-muted uppercase tracking-wider">
              Contraseña
            </label>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="px-3 py-2.5 rounded-md border border-border-default bg-bg-base text-text-primary text-sm outline-none focus:border-cyan-400 transition-colors"
              required
            />
          </div>

          {error && (
            <div className="p-2 bg-red-500/10 rounded-md text-center text-xs text-red-500 mt-1">
              {error}
            </div>
          )}

          <button 
            type="submit" 
            disabled={loading} 
            className="mt-2 p-3 rounded-md border-none bg-emerald-500 text-white text-sm font-semibold cursor-pointer hover:bg-emerald-600 transition-colors disabled:opacity-70 disabled:cursor-not-allowed"
          >
            {loading ? 'Autenticando...' : 'Ingresar'}
          </button>
        </form>
      </div>
    </div>
  );
}
