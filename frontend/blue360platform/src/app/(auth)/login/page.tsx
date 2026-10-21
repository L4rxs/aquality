"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import Image from "next/image";
import { motion } from "framer-motion";
import { Lock, User, Gauge, BrainCircuit, Waypoints, ChevronRight } from "lucide-react";
import { apiClient } from "@/lib/api/client";

export default function LoginPage() {
  const router = useRouter();
  const [loading, setLoading] = useState(false);
  const [success, setSuccess] = useState(false);
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!username.trim() || !password) {
      setError("Ingresa usuario y contraseña.");
      return;
    }
    setLoading(true);
    setError("");
    try {
      // OAuth2 password flow: la API responde 200 y fija la cookie httpOnly
      // `access_token` (el navegador la adjunta en las siguientes peticiones).
      const body = new URLSearchParams();
      body.append("username", username.trim());
      body.append("password", password);
      await apiClient.post("/auth/login", body, {
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
      });
      setSuccess(true);
      if (typeof window !== "undefined") {
        window.dispatchEvent(new CustomEvent("blue360-authorized"));
      }
      setTimeout(() => {
        router.push("/overview");
      }, 500);
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    } catch (err: any) {
      // El interceptor convierte los 401 en { message: "401_UNAUTHORIZED" }.
      const unauthorized =
        err?.message === "401_UNAUTHORIZED" || err?.response?.status === 401;
      setError(
        unauthorized
          ? "Credenciales incorrectas. Verifica usuario y contraseña."
          : "No se pudo conectar con el servidor. Intenta de nuevo."
      );
    } finally {
      setLoading(false);
    }
  };

  // Logo oficial modificado con scale-x-125 para darle la proporción ancha de símbolo de infinito del mockup
  const WaterLogo = ({ className = "" }: { className?: string }) => (
    <svg viewBox="0 0 32 32" fill="none" xmlns="http://www.w3.org/2000/svg" className={`rotate-90 scale-x-125 ${className}`}>
      <path d="M 10 2 C 20 12, 20 20, 10 30" stroke="#0284c7" strokeWidth="4" strokeLinecap="round" />
      <path d="M 22 2 C 12 12, 12 20, 22 30" stroke="#06b6d4" strokeWidth="4" strokeLinecap="round" />
    </svg>
  );

  return (
    <div className="flex h-screen w-full bg-[#0A0E1A] overflow-hidden text-white font-sans selection:bg-[#06B6D4]/30">
      
      {/* ── PANEL HERO (IZQUIERDA, 55%) ── */}
      <motion.div 
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        transition={{ duration: 0.8 }}
        className="hidden lg:flex w-[55%] relative border-r border-white/5 overflow-hidden"
      >
        <motion.div 
          className="absolute inset-0 z-0"
          animate={{ scale: [1, 1.05, 1] }}
          transition={{ duration: 20, repeat: Infinity, ease: "easeInOut" }}
        >
          <Image 
            src="/images/login-hero-bg.jpg" 
            alt="Red hidráulica digital" 
            fill 
            className="object-cover object-left opacity-90"
            priority
          />
        </motion.div>
        
        {/* Overlay gradient más suave para que se vea mejor el fondo */}
        <div className="absolute inset-0 z-10 bg-gradient-to-br from-[#0A0E1A]/80 via-[#0A0E1A]/50 to-transparent" />
        <div className="absolute inset-0 z-10 bg-gradient-to-r from-transparent via-[#06B6D4]/5 to-transparent" />

        <div className="relative z-20 flex flex-col items-center justify-center px-12 xl:px-20 h-full w-full">
          <motion.div
            initial={{ scale: 0.95, opacity: 0 }}
            animate={{ scale: 1, opacity: 1 }}
            transition={{ duration: 0.8, delay: 0.2, ease: "easeOut" }}
            className="flex flex-col items-center text-center"
          >
            {/* Animación de brillo (breathing) para el logo */}
            <motion.div
              animate={{ 
                filter: [
                  "drop-shadow(0 0 10px rgba(6,182,212,0.3))",
                  "drop-shadow(0 0 25px rgba(6,182,212,0.8))",
                  "drop-shadow(0 0 10px rgba(6,182,212,0.3))"
                ] 
              }}
              transition={{ duration: 4, repeat: Infinity, ease: "easeInOut" }}
            >
              <WaterLogo className="w-32 h-32 mb-8" />
            </motion.div>
            
            <h1 className="text-4xl xl:text-5xl font-black tracking-[0.2em] text-transparent bg-clip-text bg-gradient-to-r from-white to-gray-300 mb-3">AQUALITY</h1>
            <p className="text-lg text-[#06B6D4] font-medium tracking-[0.05em] mb-12">Digital Twin Platform</p>
          </motion.div>

          {/* Características centradas */}
          <div className="space-y-6 flex flex-col items-center">
            {[
              { icon: Gauge, text: "Monitoreo SCADA en tiempo real" },
              { icon: BrainCircuit, text: "Predicciones con Inteligencia Artificial" },
              { icon: Waypoints, text: "Gemelo Digital de Redes Hidráulicas" },
            ].map((feature, idx) => (
              <motion.div 
                key={idx}
                initial={{ opacity: 0, y: 15 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.5, delay: 0.5 + idx * 0.1 }}
                className="flex items-center gap-5 group"
              >
                <feature.icon className="w-6 h-6 text-[#06B6D4] opacity-80 group-hover:opacity-100 transition-opacity" />
                <span className="text-[15px] text-gray-300 font-medium tracking-wide group-hover:text-white transition-colors">{feature.text}</span>
              </motion.div>
            ))}
          </div>
        </div>
      </motion.div>


      {/* ── PANEL FORMULARIO (DERECHA, 45%) ── */}
      <div className="w-full lg:w-[45%] h-full bg-[#0A0E1A] flex flex-col items-center justify-center relative">
        
        <motion.div 
          animate={{ opacity: success ? 0 : 1, scale: success ? 0.98 : 1 }}
          transition={{ duration: 0.4 }}
          className="w-full max-w-[440px] px-8"
        >
          <div className="bg-[#111827] border border-white/5 p-10 rounded-2xl shadow-2xl shadow-black/50 backdrop-blur-sm relative overflow-hidden">
            
            <div className="absolute top-0 left-1/2 -translate-x-1/2 w-[80%] h-[1px] bg-gradient-to-r from-transparent via-[#06B6D4]/30 to-transparent" />

            <div className="flex flex-col items-center mb-10">
              <WaterLogo className="w-16 h-16 drop-shadow-[0_0_15px_rgba(6,182,212,0.4)] mb-6" />
              <h2 className="text-2xl font-bold tracking-wide text-white mb-2">Welcome Back</h2>
              <p className="text-[14px] text-gray-400">Sign in to your account</p>
            </div>

            <motion.form 
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.6, delay: 0.3 }}
              onSubmit={handleLogin} 
              className="space-y-6"
            >
              <div className="space-y-2 relative">
                <label className="text-[10px] font-mono font-medium text-gray-400 uppercase tracking-widest absolute -top-2 left-3 bg-[#111827] px-2 z-10">
                  Username
                </label>
                <div className="relative group">
                  <input
                    type="text"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    className="w-full bg-transparent border border-white/10 rounded-lg px-4 py-3.5 pl-11 text-[14px] font-medium text-white focus:outline-none focus:border-[#06B6D4] transition-all placeholder:text-gray-600"
                    placeholder="Enter your username"
                    required
                  />
                  <User className="absolute left-4 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-500 group-focus-within:text-[#06B6D4] transition-colors" />
                </div>
              </div>
              
              <div className="space-y-2 relative pt-2">
                <label className="text-[10px] font-mono font-medium text-gray-400 uppercase tracking-widest absolute top-0 left-3 bg-[#111827] px-2 z-10">
                  Password
                </label>
                <div className="relative group">
                  <input
                    type="password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="w-full bg-transparent border border-white/10 rounded-lg px-4 py-3.5 pl-11 text-[14px] font-medium text-white focus:outline-none focus:border-[#06B6D4] transition-all placeholder:text-gray-600"
                    placeholder="••••••••"
                    required
                  />
                  <Lock className="absolute left-4 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-500 group-focus-within:text-[#06B6D4] transition-colors" />
                </div>
              </div>

              <button 
                type="submit" 
                disabled={loading || success}
                className="w-full relative group mt-6 overflow-hidden rounded-lg bg-[#06B6D4] text-[#0A0E1A] font-bold tracking-wide py-3.5 transition-all hover:bg-[#0891B2] hover:text-white hover:shadow-[0_0_20px_rgba(6,182,212,0.4)] disabled:opacity-70"
              >
                <div className="flex items-center justify-center gap-2">
                  {loading ? (
                    <>
                      <svg className="animate-spin -ml-1 mr-2 h-4 w-4 text-current" fill="none" viewBox="0 0 24 24">
                        <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
                        <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
                      </svg>
                      <span>Authenticating...</span>
                    </>
                  ) : success ? (
                    <span>Connected</span>
                  ) : (
                    <>
                      <span>Sign In</span>
                    </>
                  )}
                </div>
              </button>
              
              {error && (
                <p className="text-[13px] text-red-400 bg-red-500/10 border border-red-500/30 rounded-lg px-4 py-2.5 text-center">
                  {error}
                </p>
              )}

              <div className="pt-4 text-center">
                <a href="#" className="text-[12px] text-gray-500 hover:text-gray-300 transition-colors border-b border-gray-600/50 pb-0.5">
                  Enterprise SSO
                </a>
              </div>
            </motion.form>
          </div>
        </motion.div>

        <div className="absolute bottom-6 w-full text-center">
          <p className="text-[11px] font-mono text-gray-600">v1.0 · Aquality Platform</p>
        </div>
      </div>
      
    </div>
  );
}
