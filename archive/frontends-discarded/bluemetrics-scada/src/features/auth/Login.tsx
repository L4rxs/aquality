import { useState } from 'react';
import { Text } from '@itwin/itwinui-react';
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
    <div style={containerStyle}>
      <div style={cardStyle}>
        <Text style={{ fontSize: 24, fontWeight: 700, marginBottom: 8, color: 'var(--scada-text-primary)' }}>
          HMI SCADA
        </Text>
        <Text style={{ fontSize: 14, color: 'var(--scada-text-muted)', marginBottom: 24 }}>
          Inicia sesión para acceder al sistema
        </Text>

        <form onSubmit={handleLogin} style={formStyle}>
          <div style={inputGroupStyle}>
            <label style={labelStyle}>Usuario</label>
            <input
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              style={inputStyle}
              required
            />
          </div>

          <div style={inputGroupStyle}>
            <label style={labelStyle}>Contraseña</label>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              style={inputStyle}
              required
            />
          </div>

          {error && <Text style={errorStyle}>{error}</Text>}

          <button type="submit" disabled={loading} style={buttonStyle}>
            {loading ? 'Autenticando...' : 'Ingresar'}
          </button>
        </form>
      </div>
    </div>
  );
}

// ── Estilos ─────────────────────────────────────────────────────────────

const containerStyle: React.CSSProperties = {
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'center',
  minHeight: '100vh',
  backgroundColor: 'var(--scada-bg-base)',
  fontFamily: 'var(--scada-font-family)',
};

const cardStyle: React.CSSProperties = {
  backgroundColor: 'var(--scada-bg-surface)',
  padding: '32px',
  borderRadius: '8px',
  border: '1px solid var(--scada-border)',
  width: '100%',
  maxWidth: '400px',
  display: 'flex',
  flexDirection: 'column',
  alignItems: 'center',
  boxShadow: '0 8px 24px rgba(0,0,0,0.2)',
};

const formStyle: React.CSSProperties = {
  width: '100%',
  display: 'flex',
  flexDirection: 'column',
  gap: '16px',
};

const inputGroupStyle: React.CSSProperties = {
  display: 'flex',
  flexDirection: 'column',
  gap: '6px',
};

const labelStyle: React.CSSProperties = {
  fontSize: '12px',
  fontWeight: 600,
  color: 'var(--scada-text-muted)',
  textTransform: 'uppercase',
  letterSpacing: '0.05em',
};

const inputStyle: React.CSSProperties = {
  padding: '10px 12px',
  borderRadius: '4px',
  border: '1px solid var(--scada-border)',
  backgroundColor: 'var(--scada-bg-base)',
  color: 'var(--scada-text-primary)',
  fontSize: '14px',
  outline: 'none',
};

const errorStyle: React.CSSProperties = {
  fontSize: '12px',
  color: 'var(--scada-alarm)',
  textAlign: 'center',
  backgroundColor: 'rgba(244, 67, 54, 0.1)',
  padding: '8px',
  borderRadius: '4px',
};

const buttonStyle: React.CSSProperties = {
  padding: '12px',
  borderRadius: '4px',
  border: 'none',
  backgroundColor: '#4caf50',
  color: '#fff',
  fontSize: '14px',
  fontWeight: 600,
  cursor: 'pointer',
  marginTop: '8px',
  transition: 'opacity 200ms',
};
