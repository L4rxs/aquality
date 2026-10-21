"use client";

// eslint-disable-next-line @typescript-eslint/no-unused-vars
import React, { useState, useEffect } from "react";
// eslint-disable-next-line @typescript-eslint/no-unused-vars
import { ChevronLeft, ChevronRight, ChevronDown, Calendar as CalendarIcon } from "lucide-react";
import { useScenarioStore } from "@/store/scenarioStore";
import { useMapStore } from "@/store/mapStore";
import { useEstadoRed, EstadoRed } from "@/hooks/useEstadoRed";

// Píldora de modo: deja claro si el mapa muestra historia simulada o pronóstico
function ModoEstadoPill({ estado }: { estado: EstadoRed | null | undefined }) {
  if (estado === undefined) return null;

  let etiqueta = "SIN DATOS";
  let clases = "bg-[#373A4F] text-white/60";
  let detalle = "No hay resultados para esta hora";

  if (estado && !estado.sin_datos) {
    if (estado.modo === "pronostico") {
      const nhits = estado.resumen?.nodos_con_nhits ?? 0;
      etiqueta = nhits > 0 ? "PRONÓSTICO · N-HiTS" : "PRONÓSTICO · PATRÓN";
      clases = "bg-[#06B6D4]/20 text-[#67E8F9] border border-[#06B6D4]/40";
      detalle = `EPANET con demanda ${nhits > 0 ? `N-HiTS en ${nhits} nodos` : "del patrón del modelo"}`
        + (estado.generado_en ? ` · generado ${new Date(estado.generado_en).toLocaleString("es-CO")}` : "");
    } else {
      etiqueta = "HISTÓRICO";
      clases = "bg-[#373A4F] text-white";
      detalle = "Resultado de la simulación horaria";
    }
  } else if (estado && estado.modo === "pronostico") {
    detalle = estado.pronostico_hasta
      ? `Pronóstico disponible hasta ${new Date(estado.pronostico_hasta).toLocaleString("es-CO")}`
      : "Aún no se ha generado el pronóstico de esta red";
  }

  return (
    <div
      title={detalle}
      className={`flex items-center px-3 h-8 rounded-md text-[10px] font-bold tracking-widest shadow-lg ${clases}`}
    >
      {etiqueta}
    </div>
  );
}

// Utilidad para dar formato a la fecha
const formatDate = (dateStr: string | undefined) => {
  if (!dateStr) return "Fecha Inválida";
  try {
    const options: Intl.DateTimeFormatOptions = { 
      weekday: 'long', 
      year: 'numeric', 
      month: '2-digit', 
      day: '2-digit' 
    };
    const d = new Date(dateStr + "T00:00:00"); // forzar UTC local
    if (isNaN(d.getTime())) return "Fecha Inválida";
    const formatted = d.toLocaleDateString('es-ES', options);
    // Ejemplo: "martes, 02/06/2026" -> Capitalizar
    return formatted.charAt(0).toUpperCase() + formatted.slice(1);
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  } catch (e) {
    return "Fecha Inválida";
  }
};

export default function MapTimeline() {
  const { simulationDate, simulationHour, setSimulationDate, setSimulationHour } = useScenarioStore();
  const selectedNetworkId = useMapStore((state) => state.selectedNetworkId) ?? 1;
  const { data: estadoRed } = useEstadoRed(selectedNetworkId, simulationDate, simulationHour);
  const [showCalendar, setShowCalendar] = useState(false);
  const getSafeDate = (d: string) => {
    const parsed = new Date(d);
    return isNaN(parsed.getTime()) ? new Date() : parsed;
  };
  const [currentMonth, setCurrentMonth] = useState(getSafeDate(simulationDate || new Date().toISOString()));

  // Generar calendario
  const getDaysInMonth = (year: number, month: number) => new Date(year, month + 1, 0).getDate();
  const getFirstDayOfMonth = (year: number, month: number) => {
    const day = new Date(year, month, 1).getDay();
    return day === 0 ? 6 : day - 1; // Ajustar para que Lunes sea 0
  };

  const daysInMonth = getDaysInMonth(currentMonth.getFullYear(), currentMonth.getMonth());
  const firstDay = getFirstDayOfMonth(currentMonth.getFullYear(), currentMonth.getMonth());
  
  const days = Array.from({ length: daysInMonth }, (_, i) => i + 1);
  const blanks = Array.from({ length: firstDay }, (_, i) => i);
  const weekDays = ['LU', 'MA', 'MI', 'JU', 'VI', 'SÁ', 'DO'];

  // Generar etiquetas de horas (0:00, 2:00 ... 22:00)
  const hours = Array.from({ length: 13 }, (_, i) => i * 2);

  const handlePrevHour = () => {
    // Restar 1 hora (60 min)
    if (simulationHour >= 60) setSimulationHour(simulationHour - 60);
  };

  const handleNextHour = () => {
    if (simulationHour <= 1440 - 60) setSimulationHour(simulationHour + 60);
  };

  const handleDateSelect = (day: number) => {
    const newDate = new Date(currentMonth.getFullYear(), currentMonth.getMonth(), day);
    // Ajustar a formato YYYY-MM-DD local
    const tzoffset = (new Date()).getTimezoneOffset() * 60000;
    const localISOTime = (new Date(newDate.getTime() - tzoffset)).toISOString().slice(0, 10);
    setSimulationDate(localISOTime);
    setShowCalendar(false);
  };

  const prevMonth = () => setCurrentMonth(new Date(currentMonth.getFullYear(), currentMonth.getMonth() - 1, 1));
  const nextMonth = () => setCurrentMonth(new Date(currentMonth.getFullYear(), currentMonth.getMonth() + 1, 1));

  // Convertir minutos a formato HH:MM
  const formatTime = (minutes: number) => {
    const h = Math.floor(minutes / 60);
    const m = minutes % 60;
    return `${h.toString().padStart(2, '0')}:${m.toString().padStart(2, '0')}`;
  };

  return (
    <>
      {/* Contenedor Flotante Central (Estilo Separado como en la imagen) */}
      <div className="fixed bottom-[100px] left-1/2 -translate-x-1/2 z-[999] flex items-center gap-1">
        
        {/* Botón Prev */}
        <button 
          onClick={handlePrevHour}
          className="flex items-center justify-center w-8 h-8 bg-[#373A4F] hover:bg-[#4B4E63] text-white rounded-md transition-colors shadow-lg"
        >
          <ChevronLeft size={16} strokeWidth={3} />
        </button>
        
        {/* Píldora de Fecha */}
        <div className="relative">
          <button 
            onClick={() => setShowCalendar(!showCalendar)}
            className="flex items-center justify-center px-4 h-8 bg-[#373A4F] hover:bg-[#4B4E63] text-white font-bold text-xs rounded-md transition-colors shadow-lg gap-2 tracking-wide"
          >
            <span>{formatDate(simulationDate)}, {formatTime(simulationHour)} AEST</span>
            <ChevronDown size={14} strokeWidth={3} />
          </button>

          {/* Popup Calendario Custom */}
          {showCalendar && (
            <div className="absolute bottom-full mb-2 left-1/2 -translate-x-1/2 p-4 bg-[#1E2336] border border-gray-700 rounded-xl shadow-2xl z-50 w-64">
              <div className="flex justify-between items-center mb-4">
                <span className="text-white font-bold text-sm">
                  {currentMonth.toLocaleDateString('es-ES', { month: 'long', year: 'numeric' }).replace(/^\w/, (c) => c.toUpperCase())}
                </span>
                <div className="flex gap-2">
                  <button onClick={prevMonth} className="text-gray-400 hover:text-white"><ChevronLeft size={16}/></button>
                  <button onClick={nextMonth} className="text-gray-400 hover:text-white"><ChevronRight size={16}/></button>
                </div>
              </div>
              
              <div className="grid grid-cols-7 gap-1 text-center mb-2">
                {weekDays.map(day => (
                  <div key={day} className="text-[10px] font-bold text-gray-500">{day}</div>
                ))}
              </div>
              
              <div className="grid grid-cols-7 gap-1 text-center">
                {blanks.map(blank => (
                  <div key={`blank-${blank}`} className="w-6 h-6"></div>
                ))}
                {days.map(day => {
                  const dateStr = new Date(currentMonth.getFullYear(), currentMonth.getMonth(), day).toISOString().split('T')[0];
                  const isSelected = simulationDate === dateStr;
                  return (
                    <button
                      key={day}
                      onClick={() => handleDateSelect(day)}
                      className={`w-7 h-7 rounded-full flex items-center justify-center text-xs transition-colors ${
                        isSelected ? 'bg-[#5B628A] text-white font-bold' : 'text-gray-300 hover:bg-white/10'
                      }`}
                    >
                      {day}
                    </button>
                  );
                })}
              </div>
            </div>
          )}
        </div>

        {/* Botón Next */}
        <button 
          onClick={handleNextHour}
          className="flex items-center justify-center w-8 h-8 bg-[#373A4F] hover:bg-[#4B4E63] text-white rounded-md transition-colors shadow-lg"
        >
          <ChevronRight size={16} strokeWidth={3} />
        </button>

        <ModoEstadoPill estado={estadoRed} />
        
      </div>

      {/* Línea de Tiempo Flotante (Transparente y con márgenes para no tocar los bordes) */}
      <div className="fixed bottom-10 left-20 right-8 z-[999]">
        <div className="relative w-full flex flex-col justify-center h-8">
          
          {/* Track Visual Background (Línea delgada) */}
          <div className="absolute w-full h-[2px] bg-[#4B4E63] rounded-full z-0 pointer-events-none">
            <div 
              className="h-full bg-[#06B6D4] transition-all duration-300 shadow-[0_0_8px_rgba(6,182,212,0.6)]"
              style={{ width: `${(simulationHour / 1440) * 100}%` }}
            />
          </div>

          {/* Rango (Input) real para interacción (en minutos) */}
          <input
            type="range"
            min="0"
            max="1440"
            step="1"
            value={simulationHour}
            onChange={(e) => setSimulationHour(Number(e.target.value))}
            className="absolute z-30 w-full h-8 cursor-pointer opacity-0"
          />

          {/* Thumb Custom */}
          <div 
            className="absolute z-20 w-4 h-4 bg-white border-2 border-[#06B6D4] rounded-full shadow-[0_0_12px_rgba(6,182,212,0.9)] pointer-events-none transition-transform duration-75 -ml-2"
            style={{ left: `${(simulationHour / 1440) * 100}%`, top: '50%', transform: 'translateY(-50%)' }}
          />

          {/* Etiquetas de Horas */}
          <div className="absolute w-full flex px-0 -top-5 pointer-events-none">
            {hours.map((h) => (
              <div key={h} className="flex flex-col items-center absolute" style={{ transform: 'translateX(-50%)', left: `${(h / 24) * 100}%` }}>
                <span className="text-[10px] font-bold text-white tracking-wider whitespace-nowrap drop-shadow-md">
                  {h}:00
                </span>
              </div>
            ))}
          </div>

        </div>
      </div>
    </>
  );
}
