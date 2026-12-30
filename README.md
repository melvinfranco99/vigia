# Vigía — Monitor de procesos en español para Arch Linux

**Vigía** muestra qué programas están funcionando en tu ordenador y te lo explica en castellano llano,
para que cualquier persona (no solo los expertos) entienda qué hace cada proceso, cuánto consume y si
usa el **procesador (CPU)** o la **tarjeta gráfica (GPU)**.

🌐 Web y descarga: **https://melvinfranco99.github.io/vigia/**

![Captura de Vigía detectando un minero de criptomonedas](assets/images/captura.png)

## Funciones

- **Procesos en español.** Cada proceso aparece con un nombre comprensible («kworker» → *Tarea interna
  del núcleo*, «pipewire» → *Servidor de sonido y vídeo*) y una explicación. Usa un catálogo propio,
  los lanzadores `.desktop` instalados (con su nombre en español) y heurísticas.
- **Vista sencilla o detallada.** Agrupa los procesos por aplicación (un navegador con 30 procesos se
  ve como uno solo) o muéstralos uno a uno.
- **¿CPU o GPU?** Detecta en qué dispositivo trabaja cada programa: procesador, gráfica integrada
  (Intel/AMD) o gráfica dedicada (NVIDIA/AMD), midiendo el uso por proceso con `fdinfo` de DRM y
  `nvidia-smi` (sin despertar la tarjeta NVIDIA si está en reposo).
- **Cambiar de dispositivo.** Los programas del usuario se pueden pasar a la CPU, a la gráfica
  integrada o a la dedicada. Los procesos del sistema, del núcleo, de otras cuentas o esenciales del
  escritorio aparecen **protegidos 🔒** y no se pueden cambiar (se explica el motivo).
- **Detección de minería de criptomonedas.** Reconoce mineros conocidos (XMRig, T-Rex, lolMiner,
  NBMiner, GMiner, SRBMiner, cpuminer, ethminer…) y parámetros típicos (`stratum+tcp://`,
  `--donate-level`, grupos de minería conocidos). Muestra un aviso, el nombre técnico y su
  **traducción al castellano**, por ejemplo:

  | Término técnico | Traducción |
  |---|---|
  | `stratum+tcp://…` | Conexión sin cifrar a un grupo de minería (pool) |
  | `-u CARTERA` | Cartera (monedero) que recibe las ganancias |
  | `--donate-level 1` | Porcentaje del tiempo de minado que se dona al autor |
  | `-a rx/0` | Algoritmo de minado: RandomX (Monero) |
  | `--cuda` / `--opencl` | Usar la tarjeta gráfica NVIDIA / OpenCL |

  Desde Vigía puedes limitarlo, pausarlo, finalizarlo o **pasarlo de CPU a GPU y viceversa**.
- **Porcentaje de rendimiento ajustable.** Cada programa muestra el % del procesador que usa y un
  deslizador de límite. En la pestaña **Reparto de rendimiento** eliges varios programas y repartes la
  potencia con deslizadores enlazados que siempre suman 100 % (p. ej. A 70 % / B 30 %).
- **Prioridad**, **pausa/reanudar**, **finalizar**, **reglas que se recuerdan** por programa,
  **notificación** al detectar minería y **modo claro/oscuro**.

## Cómo funciona por dentro (y sus límites)

- **Límite de CPU:** se aplica con un regulador por ciclos (pausa y reanuda el proceso con
  `SIGSTOP`/`SIGCONT` diez veces por segundo, como `cpulimit`). Es preciso (±0,1 puntos en las
  pruebas) y no necesita ser administrador para tus propios programas. Los límites solo duran mientras
  Vigía está abierto; al cerrarlo se liberan todos los procesos.
- **Cambio CPU ↔ GPU:** Linux no permite trasladar en caliente un programa que ya se está ejecutando
  de un dispositivo a otro. Vigía **cierra el programa y lo vuelve a abrir** con la misma orden, carpeta
  y entorno, más la configuración del destino:
  - GPU NVIDIA: PRIME render offload (`__NV_PRIME_RENDER_OFFLOAD=1`, `__GLX_VENDOR_LIBRARY_NAME=nvidia`…).
  - GPU integrada/AMD: `DRI_PRIME=pci-…`, `MESA_VK_DEVICE_SELECT`.
  - CPU: renderizado por software (`LIBGL_ALWAYS_SOFTWARE=1`, llvmpipe/lavapipe),
    `CUDA_VISIBLE_DEVICES=-1`, `--disable-gpu` en apps Chromium/Electron.
  - Mineros: sus propios parámetros (XMRig `--no-cpu --cuda`/`--opencl`, SRBMiner `--disable-cpu`/
    `--disable-gpu`, ethminer `-U`/`-G`). Los mineros que solo funcionan en GPU o solo en CPU lo indican.
  - Guarda tu trabajo antes de cambiar. La salida del programa reiniciado se guarda en `~/.local/state/vigia/`.
- **Permisos:** subir la prioridad o finalizar procesos de otra cuenta (p. ej. un minero que corre como
  root) pide la contraseña mediante polkit (`pkexec`).

## Instalación

Descarga el instalador desde la [web](https://melvinfranco99.github.io/vigia/) o desde
[Releases](https://github.com/melvinfranco99/vigia/releases/latest) y ejecuta:

```bash
sudo pacman -U vigia-x86_64.pkg.tar.zst
```

O con el script:

```bash
curl -fsSL https://github.com/melvinfranco99/vigia/releases/latest/download/instalar-vigia.sh | bash
```

O desde el código fuente:

```bash
git clone https://github.com/melvinfranco99/vigia && cd vigia/packaging/arch && makepkg -si
```

Dependencias: `python`, `pyside6`, `python-psutil`, `polkit`, `pciutils`. Opcional: `nvidia-utils`,
`vulkan-swrast`.

## Uso

- Abre **Vigía** desde el menú de aplicaciones o con `vigia`.
- `vigia --resumen` imprime un resumen en la terminal (incluida la detección de minería).
- Atajos: `Ctrl+F` buscar, `F5` actualizar.

## Desarrollo

```bash
python -m vigia                                  # ejecutar sin instalar
python -m unittest discover -s tests -t . -v     # pruebas
```

Estructura: `vigia/monitor.py` (muestreo de procesos y GPU), `vigia/catalog.py` (traducciones y
detección de minería), `vigia/control.py` (límites, prioridad, cambio de dispositivo),
`vigia/main_window.py`, `vigia/detail.py`, `vigia/share.py` (interfaz Qt), `docs/` (web de GitHub Pages),
`packaging/` (PKGBUILD e instalador).

## Licencia

MIT
