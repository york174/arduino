import { Component, signal, computed, OnInit, OnDestroy, inject } from '@angular/core';
import { DatePipe } from '@angular/common';
import { HttpClient } from '@angular/common/http';

interface EstadoAforo {
  Entradas: number;
  Salidas: number;
  AforoActual: number;
}

interface HistorialItem {
  FechaHora: string;
  Evento: string;
  AforoActual: number;
}

interface DiaTendencia {
  fecha: string;
  etiqueta: string;
  entradas: number;
  salidas: number;
}

interface EstadoPlacas {
  estado: 'stopped' | 'loading' | 'running' | 'stopping' | 'error';
  error: string | null;
  totalCapturas: number;
  fuente: string | null;
}

interface CapturaPlaca {
  id: number;
  confianza: number;
  ancho: number;
  alto: number;
  fechaHora: string;
  imagen: string;
}

type FiltroHistorial = 'TODOS' | 'ENTRADA' | 'SALIDA';
type SeccionDashboard = 'monitor' | 'historial' | 'tendencia' | 'prediccion' | 'placas';

@Component({
  selector: 'app-dashboard',
  standalone: true,
  imports: [DatePipe],
  templateUrl: './dashboard.html',
  styleUrls: ['./dashboard.css']
})
export class Dashboard implements OnInit, OnDestroy {
  private http = inject(HttpClient);
  
  readonly capacidadMaxima = 10;
  
  vehicleCount = signal<number>(0);
  entradasTotales = signal<number>(0);
  salidasTotales = signal<number>(0);
  historial = signal<HistorialItem[]>([]);
  historialCompleto = signal<HistorialItem[]>([]);
  backendConectado = signal<boolean>(false);
  seccionActiva = signal<SeccionDashboard>('monitor');
  filtroHistorial = signal<FiltroHistorial>('TODOS');
  cargandoAnalitica = signal<boolean>(false);
  errorAnalitica = signal<string | null>(null);
  historialAnaliticoCargado = signal<boolean>(false);
  estadoPlacas = signal<EstadoPlacas>({
    estado: 'stopped',
    error: null,
    totalCapturas: 0,
    fuente: null
  });
  capturasPlacas = signal<CapturaPlaca[]>([]);
  errorPlacas = signal<string | null>(null);
  controlandoPlacas = signal<boolean>(false);
  detectorActivo = computed(() => ['loading', 'running', 'stopping'].includes(this.estadoPlacas().estado));
  readonly filtrosHistorial: { valor: FiltroHistorial; etiqueta: string }[] = [
    { valor: 'TODOS', etiqueta: 'Todos' },
    { valor: 'ENTRADA', etiqueta: 'Ingresos' },
    { valor: 'SALIDA', etiqueta: 'Salidas' }
  ];
  
  private intervalo?: ReturnType<typeof setInterval>;

  espacios = computed(() => {
    return Array(this.capacidadMaxima).fill(0).map((_, index) => {
      return { id: index + 1, ocupado: index < this.vehicleCount() };
    });
  });

  isZero = computed(() => this.vehicleCount() === 0);
  espaciosLibres = computed(() => Math.max(0, this.capacidadMaxima - this.vehicleCount()));
  porcentajeOcupacion = computed(() => Math.min(100, Math.round((this.vehicleCount() / this.capacidadMaxima) * 100)));
  diasTendencia = computed(() => {
    const movimientos = this.historialCompleto();
    const conteos = new Map<string, { entradas: number; salidas: number }>();
    for (const item of movimientos) {
      if (item.Evento !== 'ENTRADA' && item.Evento !== 'SALIDA') continue;
      const fecha = item.FechaHora.slice(0, 10);
      const conteo = conteos.get(fecha) ?? { entradas: 0, salidas: 0 };
      if (item.Evento === 'ENTRADA') conteo.entradas++;
      else conteo.salidas++;
      conteos.set(fecha, conteo);
    }

    const hoy = new Date();
    return Array.from({ length: 7 }, (_, index): DiaTendencia => {
      const fecha = new Date(hoy);
      fecha.setDate(hoy.getDate() - (6 - index));
      const clave = [
        fecha.getFullYear(),
        String(fecha.getMonth() + 1).padStart(2, '0'),
        String(fecha.getDate()).padStart(2, '0')
      ].join('-');
      const conteo = conteos.get(clave) ?? { entradas: 0, salidas: 0 };
      return {
        fecha: clave,
        etiqueta: fecha.toLocaleDateString('es', { weekday: 'short', day: 'numeric' }),
        ...conteo
      };
    });
  });
  maximoMovimientosDia = computed(() => Math.max(
    1,
    ...this.diasTendencia().flatMap(dia => [dia.entradas, dia.salidas])
  ));
  totalEntradasSemana = computed(() => this.diasTendencia().reduce((total, dia) => total + dia.entradas, 0));
  totalSalidasSemana = computed(() => this.diasTendencia().reduce((total, dia) => total + dia.salidas, 0));
  tendenciaNeta = computed(() => this.totalEntradasSemana() - this.totalSalidasSemana());
  proyeccionAforo = computed(() => {
    if (!this.historialCompleto().some(item => item.Evento === 'ENTRADA' || item.Evento === 'SALIDA')) {
      return null;
    }
    const cambioDiarioPromedio = this.tendenciaNeta() / 7;
    return Math.max(0, Math.min(
      this.capacidadMaxima,
      Math.round(this.vehicleCount() + cambioDiarioPromedio)
    ));
  });
  historialAnalitico = computed(() => {
    const filtro = this.filtroHistorial();
    return [...this.historialCompleto()]
      .reverse()
      .filter(item => filtro === 'TODOS' || item.Evento === filtro);
  });

  ngOnInit() {
    this.obtenerDatos();
    this.intervalo = setInterval(() => {
      this.obtenerDatos();
      this.obtenerEstadoPlacas();
    }, 2000);
  }

  ngOnDestroy() {
    if (this.intervalo !== undefined) clearInterval(this.intervalo);
  }

  cambiarSeccion(seccion: SeccionDashboard) {
    this.seccionActiva.set(seccion);
    if (seccion === 'placas') {
      this.obtenerEstadoPlacas();
      this.obtenerCapturasPlacas();
    } else if (seccion !== 'monitor') {
      this.obtenerHistorialCompleto();
    }
  }

  navegarDesdeMenu(event: MouseEvent) {
    const enlace = event.target instanceof Element ? event.target.closest('a') : null;
    if (!enlace) return;

    event.preventDefault();
    const etiqueta = enlace.textContent?.trim().toLowerCase();
    switch (etiqueta) {
      case 'monitor en vivo':
        this.cambiarSeccion('monitor');
        break;
      case 'historial':
        this.cambiarSeccion('historial');
        break;
      case 'tendencia':
        this.cambiarSeccion('tendencia');
        break;
      case 'prediccion':
      case 'predicción':
        this.cambiarSeccion('prediccion');
        break;
      case 'reconocer placas':
        this.cambiarSeccion('placas');
        break;
    }
  }

  recargarHistorial() {
    this.obtenerHistorialCompleto();
  }

  iniciarDetectorPlacas() {
    this.controlandoPlacas.set(true);
    this.errorPlacas.set(null);
    this.http.post<EstadoPlacas>('/api/placas/iniciar', {}).subscribe({
      next: (estado) => {
        this.estadoPlacas.set(estado);
        this.controlandoPlacas.set(false);
      },
      error: (error: { error?: { error?: string } }) => {
        this.errorPlacas.set(error.error?.error ?? 'No se pudo iniciar el detector de placas.');
        this.controlandoPlacas.set(false);
        this.obtenerEstadoPlacas();
      }
    });
  }

  detenerDetectorPlacas() {
    this.controlandoPlacas.set(true);
    this.errorPlacas.set(null);
    this.http.post<EstadoPlacas>('/api/placas/detener', {}).subscribe({
      next: (estado) => {
        this.estadoPlacas.set(estado);
        this.controlandoPlacas.set(false);
      },
      error: () => {
        this.errorPlacas.set('No se pudo detener el detector de placas.');
        this.controlandoPlacas.set(false);
      }
    });
  }

  seleccionarFiltro(filtro: FiltroHistorial) {
    this.filtroHistorial.set(filtro);
  }

  alturaBarra(cantidad: number) {
    return cantidad === 0 ? 0 : Math.max(6, Math.round((cantidad / this.maximoMovimientosDia()) * 100));
  }

  private obtenerHistorialCompleto() {
    this.cargandoAnalitica.set(true);
    this.errorAnalitica.set(null);
    this.historialAnaliticoCargado.set(false);
    this.http.get<HistorialItem[]>('/api/historial?completo=true').subscribe({
      next: (data) => {
        this.historialCompleto.set(data);
        this.historialAnaliticoCargado.set(true);
        this.cargandoAnalitica.set(false);
      },
      error: () => {
        this.errorAnalitica.set('No se pudo cargar el historial. Verifica que el backend esté activo e inténtalo de nuevo.');
        this.cargandoAnalitica.set(false);
      }
    });
  }

  private obtenerDatos() {
    this.http.get<EstadoAforo>('/api/aforo').subscribe({
      next: (data) => {
        this.backendConectado.set(true);
        this.vehicleCount.set(data.AforoActual);
        this.entradasTotales.set(data.Entradas);
        this.salidasTotales.set(data.Salidas);
      },
      error: () => this.backendConectado.set(false)
    });

    this.http.get<HistorialItem[]>('/api/historial').subscribe({
      next: (data) => {
        this.historial.set([...data].reverse());
      }
    });
  }

  private obtenerEstadoPlacas() {
    this.http.get<EstadoPlacas>('/api/placas/estado').subscribe({
      next: (estado) => {
        this.estadoPlacas.set(estado);
        if (estado.estado === 'error') this.errorPlacas.set(estado.error);
        if (this.seccionActiva() === 'placas') this.obtenerCapturasPlacas();
      },
      error: () => this.errorPlacas.set('No se pudo consultar el estado del detector de placas.')
    });
  }

  private obtenerCapturasPlacas() {
    this.http.get<CapturaPlaca[]>('/api/placas/capturas').subscribe({
      next: (capturas) => this.capturasPlacas.set(capturas),
      error: () => this.errorPlacas.set('No se pudieron cargar las capturas de placas.')
    });
  }

  reset() {
    alert("Para reiniciar el contador, presiona el botón físico de Reset (Pin 8) en tu Arduino.");
  }
}