"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { Lock, Droplet } from "lucide-react";

export default function LoginPage() {
  const router = useRouter();
  const [loading, setLoading] = useState(false);

  const handleLogin = (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    // Simular autenticación exitosa para el entorno de desarrollo
    setTimeout(() => {
      // Dispatch custom event to let the app know auth is restored
      if (typeof window !== "undefined") {
        window.dispatchEvent(new CustomEvent("blue360-authorized"));
      }
      router.push("/");
    }, 1000);
  };

  return (
    <div className="min-h-screen bg-[#0A0E1A] flex flex-col justify-center items-center p-4">
      <div className="w-full max-w-md bg-white/5 border border-white/10 rounded-2xl p-8 backdrop-blur-md">
        <div className="flex flex-col items-center justify-center gap-4 mb-10">
          <div className="w-16 h-16 bg-gradient-to-tr from-[#06B6D4] to-[#8B5CF6] rounded-2xl flex items-center justify-center shadow-lg shadow-cyan-500/20">
            <span className="text-white text-xl font-black tracking-tighter">AQ</span>
          </div>
          <h1 className="text-2xl font-bold text-white tracking-wide">Aquality Platform</h1>
        </div>
        <p className="text-gray-400 text-sm mt-1 text-center mb-8">Enterprise Authentication</p>

        <form onSubmit={handleLogin} className="space-y-6">
          <div>
            <label className="block text-xs font-medium text-gray-400 uppercase tracking-wider mb-2">
              Tenant ID / Usuario
            </label>
            <input 
              type="text" 
              defaultValue="admin"
              className="w-full bg-black/40 border border-white/10 rounded-lg px-4 py-3 text-white focus:outline-none focus:border-[#06B6D4] transition-colors"
              required
            />
          </div>
          
          <div>
            <label className="block text-xs font-medium text-gray-400 uppercase tracking-wider mb-2">
              Contraseña
            </label>
            <div className="relative">
              <input 
                type="password" 
                defaultValue="password"
                className="w-full bg-black/40 border border-white/10 rounded-lg px-4 py-3 text-white focus:outline-none focus:border-[#06B6D4] transition-colors"
                required
              />
              <Lock className="absolute right-4 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-500" />
            </div>
          </div>

          <button 
            type="submit" 
            disabled={loading}
            className="w-full bg-[#06B6D4] hover:bg-[#0891B2] text-white font-medium py-3 rounded-lg transition-colors disabled:opacity-50"
          >
            {loading ? "Autenticando..." : "Ingresar a la Plataforma"}
          </button>
        </form>
      </div>
    </div>
  );
}
