"""Base de conocimiento: traduce nombres técnicos de procesos a castellano llano.

Orden de búsqueda para describir un proceso:
1. Mineros de criptomonedas conocidos (y heurísticas sobre la línea de órdenes).
2. Catálogo exacto por nombre de ejecutable.
3. Patrones (expresiones regulares) para familias de procesos.
4. Lanzadores .desktop instalados (Name[es] / Comment[es]).
5. Heurísticas genéricas.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# --------------------------------------------------------------------------- #
# Categorías
# --------------------------------------------------------------------------- #

CATEGORIES = {
    "sistema": ("Sistema", "#64748b"),
    "nucleo": ("Núcleo de Linux", "#475569"),
    "escritorio": ("Escritorio", "#0ea5e9"),
    "navegador": ("Navegador web", "#2563eb"),
    "comunicacion": ("Comunicación", "#7c3aed"),
    "multimedia": ("Multimedia", "#db2777"),
    "juegos": ("Juegos", "#16a34a"),
    "desarrollo": ("Desarrollo", "#ca8a04"),
    "ofimatica": ("Oficina", "#0891b2"),
    "red": ("Red e Internet", "#0d9488"),
    "seguridad": ("Seguridad", "#9333ea"),
    "terminal": ("Terminal", "#525252"),
    "graficos": ("Gráficos y 3D", "#ea580c"),
    "ia": ("Inteligencia artificial", "#c026d3"),
    "mineria": ("Minería de criptomonedas", "#dc2626"),
    "aplicacion": ("Aplicación", "#0f766e"),
    "desconocido": ("Otro", "#737373"),
}


def category_label(key: str) -> str:
    return CATEGORIES.get(key, CATEGORIES["desconocido"])[0]


def category_color(key: str) -> str:
    return CATEGORIES.get(key, CATEGORIES["desconocido"])[1]


@dataclass(frozen=True)
class Entry:
    friendly: str
    description: str
    category: str
    gpu_capable: bool = False
    protected: bool = False
    kind: str = ""  # navegador-chromium, navegador-firefox, electron, juego, minero, ia...


def E(friendly, description, category, gpu=False, protected=False, kind=""):
    return Entry(friendly, description, category, gpu, protected, kind)


# --------------------------------------------------------------------------- #
# Catálogo exacto (nombre del ejecutable en minúsculas)
# --------------------------------------------------------------------------- #

_SYS = "sistema"
_DESK = "escritorio"

CATALOG: dict[str, Entry] = {
    # --- Arranque y servicios básicos ---
    "systemd": E("Gestor de arranque y servicios", "Es el primer programa que arranca el ordenador y se encarga de encender y vigilar todos los demás servicios.", _SYS, protected=True),
    "init": E("Proceso inicial del sistema", "Primer programa del sistema; si se detuviera, el ordenador se apagaría.", _SYS, protected=True),
    "systemd-journald": E("Registro del sistema", "Guarda el diario de lo que ocurre en el ordenador (mensajes, avisos y errores).", _SYS, protected=True),
    "systemd-logind": E("Gestor de sesiones de usuario", "Controla quién ha iniciado sesión, el botón de apagado y la suspensión.", _SYS, protected=True),
    "systemd-udevd": E("Detector de dispositivos", "Reconoce los dispositivos que conectas (USB, ratón, discos…) y los prepara para su uso.", _SYS, protected=True),
    "systemd-resolved": E("Traductor de direcciones web", "Convierte nombres como «google.com» en direcciones numéricas de Internet.", "red", protected=True),
    "systemd-networkd": E("Gestor de red de systemd", "Configura las conexiones de red del equipo.", "red", protected=True),
    "systemd-timesyncd": E("Sincronizador de la hora", "Mantiene en hora el reloj del ordenador consultando servidores de Internet.", _SYS, protected=True),
    "systemd-oomd": E("Vigilante de memoria", "Cierra programas si la memoria se agota para evitar que el equipo se bloquee.", _SYS, protected=True),
    "systemd-userdbd": E("Base de datos de usuarios", "Proporciona información sobre las cuentas de usuario del sistema.", _SYS, protected=True),
    "systemd-homed": E("Gestor de carpetas personales", "Administra las carpetas personales de los usuarios.", _SYS, protected=True),
    "systemd-machined": E("Gestor de máquinas virtuales", "Registra contenedores y máquinas virtuales del sistema.", _SYS, protected=True),
    "(sd-pam)": E("Ayudante de inicio de sesión", "Parte interna del inicio de sesión de tu usuario.", _SYS, protected=True),
    "dbus-daemon": E("Mensajería interna", "Permite que los programas se comuniquen entre sí (por ejemplo, para avisos o el volumen).", _SYS, protected=True),
    "dbus-broker": E("Mensajería interna", "Permite que los programas se comuniquen entre sí.", _SYS, protected=True),
    "dbus-broker-launch": E("Lanzador de mensajería interna", "Pone en marcha el sistema de mensajes entre programas.", _SYS, protected=True),
    "polkitd": E("Control de permisos", "Decide qué acciones pueden hacer los usuarios y cuándo pedir la contraseña.", "seguridad", protected=True),
    "udisksd": E("Gestor de discos", "Monta memorias USB y discos cuando los conectas.", _SYS, protected=True),
    "upowerd": E("Gestor de energía", "Informa del nivel de batería y del consumo eléctrico.", _SYS, protected=True),
    "power-profiles-daemon": E("Perfiles de energía", "Cambia entre modo ahorro, equilibrado y rendimiento.", _SYS, protected=True),
    "tuned": E("Ajuste automático del rendimiento", "Optimiza el sistema según el uso.", _SYS, protected=True),
    "thermald": E("Control de temperatura", "Evita que el procesador se caliente demasiado.", _SYS, protected=True),
    "accounts-daemon": E("Gestor de cuentas de usuario", "Guarda los datos de las cuentas (nombre, foto, idioma).", _SYS, protected=True),
    "rtkit-daemon": E("Prioridad en tiempo real", "Da prioridad al sonido para que no se corte.", _SYS, protected=True),
    "cron": E("Programador de tareas", "Ejecuta tareas automáticas a horas programadas.", _SYS, protected=True),
    "crond": E("Programador de tareas", "Ejecuta tareas automáticas a horas programadas.", _SYS, protected=True),
    "agetty": E("Pantalla de acceso en modo texto", "Espera a que alguien inicie sesión en una consola de texto.", _SYS, protected=True),
    "login": E("Inicio de sesión", "Programa que pide usuario y contraseña en modo texto.", _SYS, protected=True),
    "sudo": E("Ejecutar como administrador", "Permite realizar una tarea con permisos de administrador.", "seguridad", protected=True),
    "pkexec": E("Ejecutar como administrador (gráfico)", "Pide la contraseña para realizar una tarea de administrador.", "seguridad", protected=True),
    "gnome-keyring-daemon": E("Llavero de contraseñas", "Guarda de forma segura tus contraseñas y claves.", "seguridad", protected=True),
    "kwalletd5": E("Cartera de contraseñas de KDE", "Guarda de forma segura tus contraseñas.", "seguridad", protected=True),
    "kwalletd6": E("Cartera de contraseñas de KDE", "Guarda de forma segura tus contraseñas.", "seguridad", protected=True),
    "ssh-agent": E("Agente de claves SSH", "Recuerda tus claves para conectarte a otros equipos de forma segura.", "seguridad", protected=True),
    "gpg-agent": E("Agente de cifrado GPG", "Gestiona tus claves de cifrado y firma.", "seguridad", protected=True),
    "sshd": E("Servidor de acceso remoto (SSH)", "Permite conectarse a este ordenador a distancia de forma segura.", "red", protected=True),
    "firewalld": E("Cortafuegos", "Protege el equipo bloqueando conexiones no deseadas.", "seguridad", protected=True),
    "ufw": E("Cortafuegos", "Protege el equipo bloqueando conexiones no deseadas.", "seguridad", protected=True),
    "auditd": E("Auditoría de seguridad", "Registra acciones importantes para la seguridad.", "seguridad", protected=True),
    "irqbalance": E("Reparto de interrupciones", "Reparte el trabajo de los dispositivos entre los núcleos del procesador.", _SYS, protected=True),
    "haveged": E("Generador de aleatoriedad", "Produce números aleatorios para el cifrado.", "seguridad", protected=True),
    "chronyd": E("Sincronizador de la hora", "Mantiene en hora el reloj del ordenador.", _SYS, protected=True),
    "ntpd": E("Sincronizador de la hora", "Mantiene en hora el reloj del ordenador.", _SYS, protected=True),
    "cupsd": E("Servicio de impresión", "Gestiona las impresoras y la cola de impresión.", _SYS, protected=True),
    "cups-browsed": E("Buscador de impresoras", "Detecta impresoras disponibles en la red.", _SYS, protected=True),
    "avahi-daemon": E("Descubrimiento de dispositivos en red", "Encuentra impresoras y otros equipos de tu red local.", "red", protected=True),
    "bluetoothd": E("Servicio Bluetooth", "Gestiona los dispositivos Bluetooth (auriculares, ratones…).", _SYS, protected=True),
    "NetworkManager": E("Gestor de conexiones de red", "Conecta el equipo al wifi o al cable de red.", "red", protected=True),
    "networkmanager": E("Gestor de conexiones de red", "Conecta el equipo al wifi o al cable de red.", "red", protected=True),
    "wpa_supplicant": E("Conexión wifi segura", "Se encarga de la contraseña y el cifrado del wifi.", "red", protected=True),
    "iwd": E("Servicio de wifi", "Gestiona las conexiones inalámbricas.", "red", protected=True),
    "dhcpcd": E("Obtención de dirección de red", "Pide al router una dirección para conectarse a la red.", "red", protected=True),
    "nm-applet": E("Icono de red", "Muestra el icono de conexión en la barra.", "red"),
    "modemmanager": E("Gestor de módems", "Controla módems 3G/4G/5G.", "red", protected=True),
    "ModemManager": E("Gestor de módems", "Controla módems 3G/4G/5G.", "red", protected=True),
    "containerd": E("Motor de contenedores", "Ejecuta contenedores de software aislados.", "desarrollo", protected=True),
    "dockerd": E("Servicio Docker", "Ejecuta aplicaciones dentro de contenedores aislados.", "desarrollo", protected=True),
    "libvirtd": E("Servicio de máquinas virtuales", "Administra máquinas virtuales.", "desarrollo", protected=True),
    "fwupd": E("Actualizador de firmware", "Busca e instala actualizaciones del firmware de tus dispositivos.", _SYS, protected=True),
    "packagekitd": E("Servicio de actualizaciones", "Busca e instala actualizaciones de programas.", _SYS, protected=True),
    "pacman": E("Instalador de paquetes de Arch", "Instala, actualiza o elimina programas.", _SYS, protected=True),
    "yay": E("Ayudante de AUR (yay)", "Instala programas del repositorio de la comunidad de Arch.", _SYS),
    "paru": E("Ayudante de AUR (paru)", "Instala programas del repositorio de la comunidad de Arch.", _SYS),
    "makepkg": E("Compilador de paquetes", "Construye un paquete de Arch a partir de su receta.", "desarrollo"),
    "snapd": E("Servicio de paquetes Snap", "Gestiona aplicaciones instaladas con Snap.", _SYS, protected=True),
    "flatpak-session-helper": E("Ayudante de Flatpak", "Da soporte a las aplicaciones Flatpak.", _SYS, protected=True),
    "bwrap": E("Caja de aislamiento", "Ejecuta una aplicación dentro de un entorno aislado (sandbox).", "seguridad"),
    "earlyoom": E("Vigilante de memoria", "Cierra programas cuando falta memoria para evitar bloqueos.", _SYS, protected=True),
    "smartd": E("Vigilante de discos", "Comprueba la salud de los discos duros.", _SYS, protected=True),
    "nvidia-persistenced": E("Servicio de la tarjeta NVIDIA", "Mantiene preparada la tarjeta gráfica NVIDIA.", _SYS, protected=True),
    "nvidia-powerd": E("Gestor de energía NVIDIA", "Ajusta el consumo de la tarjeta gráfica NVIDIA.", _SYS, protected=True),
    "switcheroo-control": E("Selector de tarjeta gráfica", "Permite elegir con qué gráfica se abren los programas.", _SYS, protected=True),
    "colord": E("Gestor de color", "Ajusta los colores de pantallas e impresoras.", _SYS, protected=True),
    "geoclue": E("Servicio de ubicación", "Proporciona la ubicación aproximada a las aplicaciones que la piden.", _SYS, protected=True),

    # --- Sonido ---
    "pipewire": E("Servidor de sonido y vídeo", "Lleva el sonido de tus programas a los altavoces y gestiona la cámara.", "multimedia", protected=True),
    "pipewire-pulse": E("Compatibilidad de sonido", "Permite que los programas antiguos usen el sistema de sonido moderno.", "multimedia", protected=True),
    "wireplumber": E("Gestor de sonido", "Decide por qué altavoz o micrófono suena cada cosa.", "multimedia", protected=True),
    "pulseaudio": E("Servidor de sonido", "Lleva el sonido de tus programas a los altavoces.", "multimedia", protected=True),
    "jackd": E("Servidor de audio profesional", "Sonido de baja latencia para producción musical.", "multimedia"),

    # --- Servidores gráficos y escritorios ---
    "xorg": E("Servidor gráfico (Xorg)", "Dibuja todas las ventanas en la pantalla.", _DESK, protected=True),
    "Xorg": E("Servidor gráfico (Xorg)", "Dibuja todas las ventanas en la pantalla.", _DESK, protected=True),
    "xwayland": E("Compatibilidad gráfica (XWayland)", "Permite usar programas antiguos en el escritorio moderno Wayland.", _DESK, protected=True),
    "Xwayland": E("Compatibilidad gráfica (XWayland)", "Permite usar programas antiguos en el escritorio moderno Wayland.", _DESK, protected=True),
    "gdm": E("Pantalla de inicio de sesión (GDM)", "Muestra la pantalla donde eliges usuario y escribes la contraseña.", _DESK, protected=True),
    "gdm-session-worker": E("Sesión de GDM", "Parte interna de la pantalla de inicio de sesión.", _DESK, protected=True),
    "sddm": E("Pantalla de inicio de sesión (SDDM)", "Muestra la pantalla donde eliges usuario y escribes la contraseña.", _DESK, protected=True),
    "sddm-helper": E("Ayudante de SDDM", "Parte interna de la pantalla de inicio de sesión.", _DESK, protected=True),
    "lightdm": E("Pantalla de inicio de sesión (LightDM)", "Muestra la pantalla de acceso al sistema.", _DESK, protected=True),
    "greetd": E("Pantalla de inicio de sesión (greetd)", "Muestra la pantalla de acceso al sistema.", _DESK, protected=True),
    "gnome-shell": E("Escritorio GNOME", "Dibuja el escritorio, la barra superior y las ventanas.", _DESK, protected=True),
    "gnome-session-binary": E("Sesión de GNOME", "Arranca y mantiene tu sesión de escritorio.", _DESK, protected=True),
    "gnome-settings-daemon": E("Ajustes de GNOME", "Aplica tus preferencias del escritorio.", _DESK, protected=True),
    "kwin_wayland": E("Gestor de ventanas de KDE", "Dibuja y mueve las ventanas del escritorio Plasma.", _DESK, protected=True),
    "kwin_x11": E("Gestor de ventanas de KDE", "Dibuja y mueve las ventanas del escritorio Plasma.", _DESK, protected=True),
    "plasmashell": E("Escritorio KDE Plasma", "Dibuja el panel, el menú y el fondo del escritorio.", _DESK, protected=True),
    "ksmserver": E("Sesión de KDE", "Mantiene tu sesión del escritorio Plasma.", _DESK, protected=True),
    "kded5": E("Servicios de KDE", "Servicios de fondo del escritorio KDE.", _DESK, protected=True),
    "kded6": E("Servicios de KDE", "Servicios de fondo del escritorio KDE.", _DESK, protected=True),
    "kaccess": E("Accesibilidad de KDE", "Funciones de accesibilidad del escritorio.", _DESK),
    "krunner": E("Lanzador de KDE", "Buscador rápido de programas y archivos.", _DESK),
    "xdg-desktop-portal": E("Portal del escritorio", "Permite a las aplicaciones abrir archivos o compartir pantalla de forma segura.", _DESK, protected=True),
    "xdg-desktop-portal-gtk": E("Portal del escritorio (GTK)", "Ventanas de selección de archivos para aplicaciones.", _DESK, protected=True),
    "xdg-desktop-portal-kde": E("Portal del escritorio (KDE)", "Ventanas de selección de archivos para aplicaciones.", _DESK, protected=True),
    "xdg-desktop-portal-gnome": E("Portal del escritorio (GNOME)", "Ventanas de selección de archivos para aplicaciones.", _DESK, protected=True),
    "xdg-desktop-portal-hyprland": E("Portal del escritorio (Hyprland)", "Compartir pantalla y abrir archivos en Hyprland.", _DESK, protected=True),
    "xdg-desktop-portal-wlr": E("Portal del escritorio (wlroots)", "Compartir pantalla en escritorios wlroots.", _DESK, protected=True),
    "xdg-document-portal": E("Portal de documentos", "Da acceso controlado a tus archivos a las aplicaciones aisladas.", _DESK, protected=True),
    "xdg-permission-store": E("Almacén de permisos", "Recuerda los permisos que concedes a las aplicaciones.", _DESK, protected=True),
    "at-spi-bus-launcher": E("Accesibilidad", "Permite que lectores de pantalla y otras ayudas lean las aplicaciones.", _DESK, protected=True),
    "at-spi2-registryd": E("Registro de accesibilidad", "Parte del sistema de accesibilidad.", _DESK, protected=True),
    "hyprland": E("Escritorio Hyprland", "Gestor de ventanas que dibuja todo el escritorio.", _DESK, protected=True),
    "Hyprland": E("Escritorio Hyprland", "Gestor de ventanas que dibuja todo el escritorio.", _DESK, protected=True),
    "sway": E("Escritorio Sway", "Gestor de ventanas en mosaico.", _DESK, protected=True),
    "i3": E("Gestor de ventanas i3", "Organiza las ventanas en mosaico.", _DESK, protected=True),
    "xfwm4": E("Gestor de ventanas de Xfce", "Dibuja y mueve las ventanas.", _DESK, protected=True),
    "xfce4-panel": E("Panel de Xfce", "Barra con el menú y los iconos.", _DESK),
    "xfce4-session": E("Sesión de Xfce", "Mantiene tu sesión de escritorio.", _DESK, protected=True),
    "cinnamon": E("Escritorio Cinnamon", "Dibuja el escritorio y las ventanas.", _DESK, protected=True),
    "mutter": E("Gestor de ventanas Mutter", "Dibuja y mueve las ventanas.", _DESK, protected=True),
    "waybar": E("Barra de estado (Waybar)", "Muestra la hora, la batería y otros datos en la barra.", _DESK),
    "polybar": E("Barra de estado (Polybar)", "Muestra la hora, la batería y otros datos en la barra.", _DESK),
    "dunst": E("Notificaciones", "Muestra los avisos emergentes.", _DESK),
    "mako": E("Notificaciones", "Muestra los avisos emergentes.", _DESK),
    "swaync": E("Centro de notificaciones", "Muestra y guarda los avisos.", _DESK),
    "bspwm": E("Gestor de ventanas bspwm", "Organiza las ventanas en mosaico.", _DESK, protected=True),
    "sxhkd": E("Atajos de teclado (sxhkd)", "Ejecuta acciones al pulsar combinaciones de teclas.", _DESK),
    "bspc": E("Control de bspwm", "Envía órdenes al gestor de ventanas.", _DESK),
    "eww": E("Widgets del escritorio (eww)", "Dibuja barras y paneles personalizados.", _DESK),
    "mpd": E("Servidor de música (MPD)", "Reproduce tu biblioteca de música en segundo plano.", "multimedia"),
    "lxpolkit": E("Ventana de contraseña de administrador", "Pide la contraseña cuando un programa necesita permisos.", "seguridad", protected=True),
    "polkit-gnome-authentication-agent-1": E("Ventana de contraseña de administrador", "Pide la contraseña cuando un programa necesita permisos.", "seguridad", protected=True),
    "containerd-shim-runc-v2": E("Contenedor en marcha", "Mantiene en funcionamiento un contenedor de Docker.", "desarrollo", protected=True),
    "docker-proxy": E("Puente de red de Docker", "Conecta un contenedor con la red.", "desarrollo", protected=True),
    "fusermount3": E("Montaje de unidades", "Conecta una unidad o carpeta virtual.", _SYS),
    "pactl": E("Control de sonido", "Consulta o cambia el volumen.", "multimedia"),
    "sleep": E("Espera", "Orden que simplemente espera un tiempo.", "terminal"),
    "timeout": E("Límite de tiempo", "Ejecuta una orden con un tiempo máximo.", "terminal"),
    "libinput-debug-events": E("Lector de eventos de entrada", "Escucha el teclado, ratón o panel táctil.", _DESK),
    "picom": E("Efectos de ventanas", "Añade transparencias y sombras a las ventanas.", _DESK, gpu=True),
    "swww-daemon": E("Fondo de pantalla", "Dibuja el fondo del escritorio.", _DESK),
    "hyprpaper": E("Fondo de pantalla", "Dibuja el fondo del escritorio.", _DESK),
    "rofi": E("Lanzador de aplicaciones", "Menú para buscar y abrir programas.", _DESK),
    "wofi": E("Lanzador de aplicaciones", "Menú para buscar y abrir programas.", _DESK),
    "nautilus": E("Explorador de archivos", "Te permite ver y organizar tus carpetas y archivos.", _DESK),
    "dolphin": E("Explorador de archivos", "Te permite ver y organizar tus carpetas y archivos.", _DESK),
    "thunar": E("Explorador de archivos", "Te permite ver y organizar tus carpetas y archivos.", _DESK),
    "nemo": E("Explorador de archivos", "Te permite ver y organizar tus carpetas y archivos.", _DESK),
    "baloo_file": E("Indexador de archivos de KDE", "Prepara la búsqueda rápida de tus archivos.", _DESK),
    "tracker-miner-fs-3": E("Indexador de archivos", "Prepara la búsqueda rápida de tus archivos (no tiene relación con criptomonedas).", _DESK),
    "gvfsd": E("Sistema de archivos virtual", "Permite abrir carpetas de red, móviles y discos externos.", _DESK, protected=True),
    "evolution-data-server": E("Datos de calendario y contactos", "Guarda tu agenda y contactos para el escritorio.", _DESK),

    # --- Terminales y shells ---
    "bash": E("Intérprete de órdenes (Bash)", "Ventana de texto donde se escriben órdenes.", "terminal"),
    "zsh": E("Intérprete de órdenes (Zsh)", "Ventana de texto donde se escriben órdenes.", "terminal"),
    "fish": E("Intérprete de órdenes (Fish)", "Ventana de texto donde se escriben órdenes.", "terminal"),
    "sh": E("Intérprete de órdenes", "Ejecuta pequeños guiones de órdenes.", "terminal"),
    "konsole": E("Terminal de KDE", "Ventana para escribir órdenes.", "terminal", gpu=True),
    "gnome-terminal-server": E("Terminal de GNOME", "Ventana para escribir órdenes.", "terminal"),
    "kitty": E("Terminal Kitty", "Ventana para escribir órdenes (acelerada por gráfica).", "terminal", gpu=True),
    "alacritty": E("Terminal Alacritty", "Ventana para escribir órdenes (acelerada por gráfica).", "terminal", gpu=True),
    "foot": E("Terminal Foot", "Ventana para escribir órdenes.", "terminal"),
    "wezterm-gui": E("Terminal WezTerm", "Ventana para escribir órdenes.", "terminal", gpu=True),
    "ghostty": E("Terminal Ghostty", "Ventana para escribir órdenes.", "terminal", gpu=True),
    "tmux: server": E("Multiplexor de terminal (tmux)", "Mantiene varias sesiones de terminal abiertas.", "terminal"),
    "tmux": E("Multiplexor de terminal (tmux)", "Mantiene varias sesiones de terminal abiertas.", "terminal"),
    "screen": E("Multiplexor de terminal (screen)", "Mantiene sesiones de terminal abiertas.", "terminal"),
    "htop": E("Monitor de procesos (htop)", "Muestra los programas en marcha en modo texto.", "terminal"),
    "btop": E("Monitor de recursos (btop)", "Muestra el uso del ordenador en modo texto.", "terminal"),
    "top": E("Monitor de procesos (top)", "Muestra los programas en marcha en modo texto.", "terminal"),
    "nvtop": E("Monitor de tarjeta gráfica", "Muestra el uso de la gráfica en modo texto.", "terminal"),

    # --- Navegadores ---
    "firefox": E("Navegador Firefox", "Programa para navegar por Internet.", "navegador", gpu=True, kind="firefox"),
    "firefox-bin": E("Navegador Firefox", "Programa para navegar por Internet.", "navegador", gpu=True, kind="firefox"),
    "librewolf": E("Navegador LibreWolf", "Programa para navegar por Internet con más privacidad.", "navegador", gpu=True, kind="firefox"),
    "chrome": E("Navegador Google Chrome", "Programa para navegar por Internet.", "navegador", gpu=True, kind="chromium"),
    "google-chrome": E("Navegador Google Chrome", "Programa para navegar por Internet.", "navegador", gpu=True, kind="chromium"),
    "chromium": E("Navegador Chromium", "Programa para navegar por Internet.", "navegador", gpu=True, kind="chromium"),
    "brave": E("Navegador Brave", "Programa para navegar por Internet.", "navegador", gpu=True, kind="chromium"),
    "vivaldi-bin": E("Navegador Vivaldi", "Programa para navegar por Internet.", "navegador", gpu=True, kind="chromium"),
    "opera": E("Navegador Opera", "Programa para navegar por Internet.", "navegador", gpu=True, kind="chromium"),
    "msedge": E("Navegador Microsoft Edge", "Programa para navegar por Internet.", "navegador", gpu=True, kind="chromium"),
    "zen-bin": E("Navegador Zen", "Programa para navegar por Internet.", "navegador", gpu=True, kind="firefox"),
    "epiphany": E("Navegador Web de GNOME", "Programa para navegar por Internet.", "navegador", gpu=True),

    # --- Comunicación ---
    "discord": E("Discord", "Chat de voz y texto con amigos y comunidades.", "comunicacion", gpu=True, kind="chromium"),
    "Discord": E("Discord", "Chat de voz y texto con amigos y comunidades.", "comunicacion", gpu=True, kind="chromium"),
    "telegram-desktop": E("Telegram", "Aplicación de mensajería.", "comunicacion", gpu=True),
    "signal-desktop": E("Signal", "Mensajería cifrada.", "comunicacion", gpu=True, kind="chromium"),
    "slack": E("Slack", "Chat de trabajo en equipo.", "comunicacion", gpu=True, kind="chromium"),
    "teams-for-linux": E("Microsoft Teams", "Reuniones y chat de trabajo.", "comunicacion", gpu=True, kind="chromium"),
    "zoom": E("Zoom", "Videollamadas y reuniones.", "comunicacion", gpu=True),
    "thunderbird": E("Correo Thunderbird", "Programa de correo electrónico.", "comunicacion", gpu=True, kind="firefox"),
    "evolution": E("Correo Evolution", "Correo, calendario y contactos.", "comunicacion"),
    "element-desktop": E("Element", "Chat seguro (Matrix).", "comunicacion", gpu=True, kind="chromium"),

    # --- Multimedia ---
    "vlc": E("Reproductor VLC", "Reproduce vídeos y música.", "multimedia", gpu=True),
    "mpv": E("Reproductor mpv", "Reproduce vídeos y música.", "multimedia", gpu=True),
    "totem": E("Reproductor de vídeos", "Reproduce películas y vídeos.", "multimedia", gpu=True),
    "spotify": E("Spotify", "Escucha música por Internet.", "multimedia", gpu=True, kind="chromium"),
    "rhythmbox": E("Reproductor de música", "Organiza y reproduce tu música.", "multimedia"),
    "elisa": E("Reproductor de música", "Organiza y reproduce tu música.", "multimedia"),
    "obs": E("OBS Studio", "Graba la pantalla o emite en directo.", "multimedia", gpu=True),
    "ffmpeg": E("Conversor de vídeo (FFmpeg)", "Convierte, recorta o comprime vídeo y audio.", "multimedia", gpu=True, kind="ffmpeg"),
    "handbrake": E("HandBrake", "Convierte y comprime vídeos.", "multimedia", gpu=True),
    "ghb": E("HandBrake", "Convierte y comprime vídeos.", "multimedia", gpu=True),
    "kdenlive": E("Editor de vídeo Kdenlive", "Edita y monta vídeos.", "multimedia", gpu=True),
    "shotcut": E("Editor de vídeo Shotcut", "Edita y monta vídeos.", "multimedia", gpu=True),
    "davinci-resolve": E("DaVinci Resolve", "Edición de vídeo profesional.", "multimedia", gpu=True),
    "resolve": E("DaVinci Resolve", "Edición de vídeo profesional.", "multimedia", gpu=True),
    "audacity": E("Editor de audio Audacity", "Graba y edita sonido.", "multimedia"),
    "easyeffects": E("Efectos de sonido", "Ecualiza y mejora el sonido del sistema.", "multimedia"),
    "pavucontrol": E("Control de volumen", "Ajusta el volumen de cada programa.", "multimedia"),

    # --- Gráficos / 3D ---
    "gimp": E("Editor de imágenes GIMP", "Retoca fotos y crea imágenes.", "graficos", gpu=True),
    "gimp-2.10": E("Editor de imágenes GIMP", "Retoca fotos y crea imágenes.", "graficos", gpu=True),
    "krita": E("Pintura digital Krita", "Programa de dibujo y pintura.", "graficos", gpu=True),
    "inkscape": E("Dibujo vectorial Inkscape", "Crea logotipos e ilustraciones.", "graficos", gpu=True),
    "blender": E("Blender (3D)", "Modelado, animación y renderizado en 3D.", "graficos", gpu=True, kind="blender"),
    "darktable": E("Revelado de fotos darktable", "Edita fotografías en formato RAW.", "graficos", gpu=True),
    "freecad": E("FreeCAD", "Diseño de piezas en 3D.", "graficos", gpu=True),

    # --- Ofimática ---
    "soffice.bin": E("LibreOffice", "Procesador de textos, hojas de cálculo y presentaciones.", "ofimatica", gpu=True),
    "libreoffice": E("LibreOffice", "Procesador de textos, hojas de cálculo y presentaciones.", "ofimatica", gpu=True),
    "okular": E("Visor de documentos", "Abre archivos PDF y otros documentos.", "ofimatica"),
    "evince": E("Visor de documentos", "Abre archivos PDF.", "ofimatica"),
    "obsidian": E("Obsidian", "Toma de notas.", "ofimatica", gpu=True, kind="chromium"),

    # --- Desarrollo ---
    "code": E("Visual Studio Code", "Editor de código.", "desarrollo", gpu=True, kind="chromium"),
    "code-oss": E("Code - OSS", "Editor de código.", "desarrollo", gpu=True, kind="chromium"),
    "codium": E("VSCodium", "Editor de código.", "desarrollo", gpu=True, kind="chromium"),
    "cursor": E("Editor Cursor", "Editor de código con IA.", "desarrollo", gpu=True, kind="chromium"),
    "electron": E("Aplicación Electron", "Aplicación de escritorio hecha con tecnología web.", "aplicacion", gpu=True, kind="chromium"),
    "java": E("Programa Java", "Aplicación escrita en Java.", "desarrollo"),
    "node": E("Node.js", "Ejecuta programas escritos en JavaScript.", "desarrollo"),
    "python": E("Programa en Python", "Ejecuta un programa escrito en Python.", "desarrollo"),
    "python3": E("Programa en Python", "Ejecuta un programa escrito en Python.", "desarrollo"),
    "gcc": E("Compilador C (GCC)", "Convierte código fuente en programas.", "desarrollo"),
    "cc1": E("Compilador C", "Convierte código fuente en programas.", "desarrollo"),
    "cc1plus": E("Compilador C++", "Convierte código fuente en programas.", "desarrollo"),
    "rustc": E("Compilador Rust", "Convierte código fuente en programas.", "desarrollo"),
    "cargo": E("Gestor de proyectos Rust", "Compila proyectos de Rust.", "desarrollo"),
    "make": E("Automatizador de compilación", "Ejecuta los pasos para construir un programa.", "desarrollo"),
    "ninja": E("Automatizador de compilación", "Ejecuta los pasos para construir un programa.", "desarrollo"),
    "git": E("Control de versiones Git", "Gestiona el historial de cambios de un proyecto.", "desarrollo"),
    "claude": E("Claude Code", "Asistente de programación con IA en la terminal.", "ia"),
    "codex": E("Codex", "Asistente de programación con IA en la terminal.", "ia"),
    "nvim": E("Editor Neovim", "Editor de texto en terminal.", "desarrollo"),
    "vim": E("Editor Vim", "Editor de texto en terminal.", "desarrollo"),

    # --- IA ---
    "ollama": E("Ollama (IA local)", "Ejecuta modelos de inteligencia artificial en tu ordenador.", "ia", gpu=True, kind="cuda"),
    "llama-server": E("Servidor de IA local (llama.cpp)", "Ejecuta modelos de lenguaje en tu ordenador.", "ia", gpu=True, kind="cuda"),
    "llama-cli": E("IA local (llama.cpp)", "Ejecuta modelos de lenguaje en tu ordenador.", "ia", gpu=True, kind="cuda"),

    # --- Juegos ---
    "steam": E("Steam", "Tienda y biblioteca de videojuegos.", "juegos", gpu=True),
    "steamwebhelper": E("Navegador interno de Steam", "Muestra la tienda y la biblioteca de Steam.", "juegos", gpu=True, kind="chromium"),
    "lutris": E("Lutris", "Gestor de juegos.", "juegos"),
    "heroic": E("Heroic Games Launcher", "Lanzador de juegos de Epic y GOG.", "juegos", gpu=True, kind="chromium"),
    "wine": E("Wine", "Permite ejecutar programas de Windows.", "juegos", gpu=True),
    "wine64": E("Wine", "Permite ejecutar programas de Windows.", "juegos", gpu=True),
    "wineserver": E("Servidor de Wine", "Parte interna para ejecutar programas de Windows.", "juegos"),
    "gamescope": E("Gamescope", "Ventana especial optimizada para juegos.", "juegos", gpu=True),
    "gamemoded": E("GameMode", "Optimiza el sistema mientras juegas.", "juegos", protected=True),
    "minecraft-launcher": E("Lanzador de Minecraft", "Abre el juego Minecraft.", "juegos", gpu=True),
    "glxgears": E("Prueba gráfica (glxgears)", "Pequeña demostración 3D para probar la gráfica.", "juegos", gpu=True),
    "vkcube": E("Prueba gráfica Vulkan (vkcube)", "Pequeña demostración 3D para probar la gráfica.", "juegos", gpu=True),
    "glmark2": E("Prueba de rendimiento gráfico", "Mide la potencia de la tarjeta gráfica.", "juegos", gpu=True),

    # --- Red ---
    "transmission-gtk": E("Descargas Torrent (Transmission)", "Descarga archivos por la red P2P.", "red"),
    "qbittorrent": E("Descargas Torrent (qBittorrent)", "Descarga archivos por la red P2P.", "red"),
    "syncthing": E("Sincronización Syncthing", "Sincroniza carpetas entre tus dispositivos.", "red"),
    "dropbox": E("Dropbox", "Sincroniza tus archivos en la nube.", "red"),
    "openvpn": E("Conexión VPN", "Crea un túnel privado y cifrado por Internet.", "red", protected=True),
    "tailscaled": E("Red privada Tailscale", "Conecta tus dispositivos en una red privada.", "red", protected=True),
    "nginx": E("Servidor web Nginx", "Sirve páginas web.", "red"),
    "postgres": E("Base de datos PostgreSQL", "Guarda y consulta datos.", "desarrollo"),
    "mysqld": E("Base de datos MySQL", "Guarda y consulta datos.", "desarrollo"),
    "mariadbd": E("Base de datos MariaDB", "Guarda y consulta datos.", "desarrollo"),
    "redis-server": E("Base de datos Redis", "Almacén de datos en memoria.", "desarrollo"),

    # --- Propio ---
    "vigia": E("Vigía (este programa)", "El monitor de procesos que estás usando ahora.", _DESK, protected=True),
}

# --------------------------------------------------------------------------- #
# Patrones para familias de procesos
# --------------------------------------------------------------------------- #

PATTERNS: list[tuple[re.Pattern[str], Entry]] = [
    (re.compile(r"^kworker/"), E("Tarea interna del núcleo", "Pequeño trabajo interno de Linux (discos, red, energía…). Es normal ver muchos.", "nucleo", protected=True)),
    (re.compile(r"^ksoftirqd/"), E("Atención de interrupciones", "Procesa avisos de los dispositivos cuando hay mucho trabajo.", "nucleo", protected=True)),
    (re.compile(r"^migration/"), E("Reparto entre núcleos", "Mueve tareas entre los núcleos del procesador para equilibrar la carga.", "nucleo", protected=True)),
    (re.compile(r"^rcu_|^rcuo|^rcub"), E("Sincronización del núcleo", "Mecanismo interno que coordina el acceso a datos compartidos.", "nucleo", protected=True)),
    (re.compile(r"^cpuhp/"), E("Encendido de núcleos", "Activa y desactiva núcleos del procesador.", "nucleo", protected=True)),
    (re.compile(r"^idle_inject/"), E("Control térmico del núcleo", "Introduce pausas para enfriar el procesador.", "nucleo", protected=True)),
    (re.compile(r"^irq/"), E("Interrupción de dispositivo", "Atiende las señales de un dispositivo concreto.", "nucleo", protected=True)),
    (re.compile(r"^jbd2/|^ext4"), E("Diario del sistema de archivos", "Protege tus archivos ante cortes de luz (ext4).", "nucleo", protected=True)),
    (re.compile(r"^btrfs"), E("Tarea del sistema de archivos Btrfs", "Mantiene en orden el disco Btrfs.", "nucleo", protected=True)),
    (re.compile(r"^xfs"), E("Tarea del sistema de archivos XFS", "Mantiene en orden el disco XFS.", "nucleo", protected=True)),
    (re.compile(r"^nvme"), E("Controlador de disco NVMe", "Gestiona el disco SSD rápido.", "nucleo", protected=True)),
    (re.compile(r"^kswapd"), E("Gestor de memoria de intercambio", "Libera memoria moviendo datos al disco.", "nucleo", protected=True)),
    (re.compile(r"^kthreadd$"), E("Creador de tareas del núcleo", "Origen de todas las tareas internas de Linux.", "nucleo", protected=True)),
    (re.compile(r"^(card\d|i915|amdgpu|nvidia|nv_queue|gfx|drm|ttm)"), E("Tarea del controlador gráfico", "Trabajo interno del controlador de la tarjeta gráfica.", "nucleo", protected=True)),
    (re.compile(r"^(kcompactd|khugepaged|kauditd|khungtaskd|oom_reaper|writeback|kblockd|kintegrityd|ata_sff|scsi_|watchdog|kdevtmpfs|netns|zswap|kthrotld|acpi_|blkcg|edac|devfreq|cryptd|ipv6_|mld|inet_frag|tpm|kstrp|charger|hwrng|psimon|pool_)"), E("Tarea interna del núcleo", "Servicio interno de Linux; funciona solo y no debe tocarse.", "nucleo", protected=True)),
    (re.compile(r"^systemd-"), E("Servicio de systemd", "Componente del sistema que gestiona una parte del ordenador.", _SYS, protected=True)),
    (re.compile(r"^(gvfs|gsd-|gnome-.*-daemon|evolution-)"), E("Servicio del escritorio GNOME", "Componente de fondo del escritorio.", _DESK, protected=True)),
    (re.compile(r"^(kde|kio|plasma|org_kde|kactivitymanage|kglobalaccel|polkit-kde)"), E("Servicio del escritorio KDE", "Componente de fondo del escritorio Plasma.", _DESK, protected=True)),
    (re.compile(r"^xdg-"), E("Servicio de integración del escritorio", "Ayuda a las aplicaciones a integrarse con el escritorio.", _DESK, protected=True)),
    (re.compile(r"^(chrome_crashpad|crashpad_handler)"), E("Gestor de fallos", "Recoge informes si un programa se cierra inesperadamente.", "aplicacion")),
    (re.compile(r"^(wine|.*\.exe$)"), E("Programa de Windows", "Programa de Windows ejecutándose mediante Wine/Proton.", "juegos", gpu=True)),
    (re.compile(r"^(proton|pressure-vessel|reaper|steam-runtime)"), E("Componente de Steam/Proton", "Prepara el entorno para ejecutar juegos.", "juegos", gpu=True)),
    (re.compile(r"^(isolated web co|web content|webextensions|privileged cont|rdd process|socket process|utility process|forkserver|gpu process)$"), E("Pestaña o componente de Firefox", "Parte de Firefox que muestra una página o una extensión.", "navegador", gpu=True, kind="firefox")),
]


# --------------------------------------------------------------------------- #
# Minería de criptomonedas
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class Miner:
    friendly: str
    coins: str
    cpu: bool
    cuda: bool
    opencl: bool
    family: str  # "xmrig", "ccminer", "generic", "cpuminer"


MINERS: dict[str, Miner] = {
    "xmrig": Miner("Minero XMRig", "Monero (XMR) y otras", True, True, True, "xmrig"),
    "xmrig-cuda": Miner("Minero XMRig (versión CUDA)", "Monero (XMR) y otras", True, True, True, "xmrig"),
    "xmrig-notls": Miner("Minero XMRig", "Monero (XMR) y otras", True, True, True, "xmrig"),
    "xmr-stak": Miner("Minero XMR-Stak", "Monero (XMR)", True, True, True, "xmrstak"),
    "xmr-stak-rx": Miner("Minero XMR-Stak RX", "Monero (XMR)", True, False, False, "xmrstak"),
    "p2pool": Miner("Nodo P2Pool", "Monero (XMR)", True, False, False, "generic"),
    "monerod": Miner("Nodo de Monero", "Monero (XMR)", True, False, False, "generic"),
    "t-rex": Miner("Minero T-Rex", "Ravencoin, Ethereum Classic, Ergo…", False, True, False, "generic"),
    "lolminer": Miner("Minero lolMiner", "Ethereum Classic, Ergo, Kaspa…", False, True, True, "generic"),
    "nbminer": Miner("Minero NBMiner", "Ethereum Classic, Ravencoin…", False, True, True, "generic"),
    "gminer": Miner("Minero GMiner", "Ethereum Classic, Kaspa, Ergo…", False, True, True, "generic"),
    "miner": Miner("Minero GMiner", "Varias criptomonedas", False, True, True, "generic"),
    "phoenixminer": Miner("Minero PhoenixMiner", "Ethereum Classic", False, True, True, "generic"),
    "ethminer": Miner("Minero Ethminer", "Ethereum Classic", False, True, True, "ethminer"),
    "teamredminer": Miner("Minero TeamRedMiner", "Varias (tarjetas AMD)", False, False, True, "generic"),
    "srbminer-multi": Miner("Minero SRBMiner-MULTI", "Varias criptomonedas", True, True, True, "srb"),
    "nanominer": Miner("Minero nanominer", "Varias criptomonedas", True, True, True, "generic"),
    "bzminer": Miner("Minero BzMiner", "Kaspa, Alephium…", False, True, True, "generic"),
    "rigel": Miner("Minero Rigel", "Varias criptomonedas", False, True, False, "generic"),
    "onezerominer": Miner("Minero OneZeroMiner", "Varias criptomonedas", False, True, False, "generic"),
    "ccminer": Miner("Minero ccminer", "Varias criptomonedas", False, True, False, "ccminer"),
    "cpuminer": Miner("Minero cpuminer", "Bitcoin, Litecoin y otras", True, False, False, "cpuminer"),
    "cpuminer-opt": Miner("Minero cpuminer-opt", "Varias criptomonedas", True, False, False, "cpuminer"),
    "minerd": Miner("Minero minerd (cpuminer)", "Bitcoin, Litecoin y otras", True, False, False, "cpuminer"),
    "cgminer": Miner("Minero CGMiner", "Bitcoin (con hardware ASIC)", True, False, True, "generic"),
    "bfgminer": Miner("Minero BFGMiner", "Bitcoin (con hardware ASIC)", True, False, True, "generic"),
    "ethminer-cuda": Miner("Minero Ethminer", "Ethereum Classic", False, True, False, "ethminer"),
    "kawpowminer": Miner("Minero KawPowMiner", "Ravencoin", False, True, True, "ethminer"),
    "wildrig-multi": Miner("Minero WildRig", "Varias (AMD/NVIDIA)", False, True, True, "generic"),
    "verthashminer": Miner("Minero Verthash", "Vertcoin", False, True, True, "generic"),
}

MINER_CMDLINE_HINTS = re.compile(
    r"(stratum\+(tcp|ssl|tls)://|--donate-level|--coin[= ]|--algo[= ]|\b-a\s+(rx/|kawpow|ethash|etchash|autolykos|kheavyhash|randomx|cn/)"
    r"|nicehash|minexmr|supportxmr|hashvault|nanopool|2miners|f2pool|ethermine|herominers|unmineable|moneroocean|c3pool|kryptex)",
    re.IGNORECASE,
)

# Términos técnicos que pueden aparecer en la línea de órdenes y su traducción.
TERMS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"^stratum\+tcp://", re.I), "Conexión sin cifrar a un grupo de minería (pool)"),
    (re.compile(r"^stratum\+(ssl|tls)://", re.I), "Conexión cifrada a un grupo de minería (pool)"),
    (re.compile(r"^(-o|--url|--pool|-P|--server)$"), "Dirección del grupo de minería (pool) al que se envía el trabajo"),
    (re.compile(r"^(-u|--user|--wallet|-w|--address)$"), "Cartera (monedero) que recibe las ganancias"),
    (re.compile(r"^(-p|--pass|--password)$"), "Contraseña o nombre del equipo para el grupo de minería"),
    (re.compile(r"^(--rig-id|--worker|--rig)$"), "Nombre con el que este ordenador aparece en el grupo de minería"),
    (re.compile(r"^--donate-level"), "Porcentaje del tiempo de minado que se dona al autor del programa"),
    (re.compile(r"^(-t|--threads|--cpu-threads)$"), "Número de hilos (núcleos del procesador) que se usan para minar"),
    (re.compile(r"^--cpu-max-threads-hint"), "Porcentaje máximo de núcleos del procesador que puede usar"),
    (re.compile(r"^--cpu-priority"), "Prioridad del minado frente a otros programas"),
    (re.compile(r"^--no-cpu$"), "No usar el procesador (CPU) para minar"),
    (re.compile(r"^--cpu$"), "Usar el procesador (CPU) para minar"),
    (re.compile(r"^--cuda$"), "Usar la tarjeta gráfica NVIDIA (CUDA) para minar"),
    (re.compile(r"^--no-cuda$"), "No usar la tarjeta gráfica NVIDIA"),
    (re.compile(r"^--opencl$"), "Usar la tarjeta gráfica mediante OpenCL (AMD, Intel o NVIDIA)"),
    (re.compile(r"^--no-opencl$"), "No usar OpenCL"),
    (re.compile(r"^(--cuda-devices|--devices|-d|--cuda-device)"), "Qué tarjetas gráficas se usan"),
    (re.compile(r"^(-a|--algo|--algorithm)$"), "Algoritmo (método matemático) de minado"),
    (re.compile(r"^--coin"), "Criptomoneda que se está minando"),
    (re.compile(r"^(-B|--background)$"), "Funcionar oculto en segundo plano"),
    (re.compile(r"^--tls$"), "Cifrar la conexión con el grupo de minería"),
    (re.compile(r"^--keepalive|^-k$"), "Mantener la conexión abierta con el grupo de minería"),
    (re.compile(r"^--nicehash$"), "Modo compatible con NiceHash (mercado de potencia de minado)"),
    (re.compile(r"^--huge-pages|^--hugepages"), "Usar páginas de memoria grandes para minar más rápido"),
    (re.compile(r"^--randomx"), "Ajuste del algoritmo RandomX (Monero)"),
    (re.compile(r"^(-c|--config)$"), "Archivo de configuración"),
    (re.compile(r"^--log-file|^-l$"), "Archivo donde guarda su registro"),
    (re.compile(r"^--api|^--http"), "Panel de control remoto del minero"),
    (re.compile(r"^--pause-on-battery"), "Pausar el minado cuando el portátil funciona con batería"),
    (re.compile(r"^--pause-on-active"), "Pausar el minado mientras usas el ordenador"),
    (re.compile(r"^--disable-gpu"), "No usar la tarjeta gráfica"),
    (re.compile(r"^--enable-gpu|^--use-gl|^--use-angle"), "Opciones de aceleración gráfica"),
    (re.compile(r"^--type=renderer"), "Pestaña o página web (motor de dibujo)"),
    (re.compile(r"^--type=gpu-process"), "Componente que usa la tarjeta gráfica"),
    (re.compile(r"^--type=utility"), "Componente auxiliar (red, audio, almacenamiento…)"),
    (re.compile(r"^--type=zygote"), "Plantilla para crear nuevas pestañas rápidamente"),
    (re.compile(r"^--type=crashpad"), "Recogida de informes de error"),
    (re.compile(r"^-hwaccel|^-c:v|^-vcodec"), "Opciones de codificación/aceleración de vídeo"),
]

ALGOS = {
    "rx/0": "RandomX (Monero)", "randomx": "RandomX (Monero)", "rx/wow": "RandomX Wownero",
    "cn/r": "CryptoNight R", "cn/half": "CryptoNight Half", "kawpow": "KawPow (Ravencoin)",
    "ethash": "Ethash (Ethereum)", "etchash": "Etchash (Ethereum Classic)",
    "autolykos2": "Autolykos 2 (Ergo)", "kheavyhash": "kHeavyHash (Kaspa)", "sha256d": "SHA-256 (Bitcoin)",
    "scrypt": "Scrypt (Litecoin/Dogecoin)", "ghostrider": "GhostRider (Raptoreum)",
    "verthash": "Verthash (Vertcoin)", "octopus": "Octopus (Conflux)", "blake3": "Blake3 (Alephium)",
    "karlsenhash": "KarlsenHash (Karlsen)", "equihash": "Equihash (Zcash)", "argon2": "Argon2",
}


@dataclass
class Description:
    friendly: str
    description: str
    category: str
    gpu_capable: bool = False
    protected: bool = False
    kind: str = ""
    miner: Miner | None = None
    miner_reasons: list[str] = field(default_factory=list)
    source: str = "catálogo"


def _base(name: str) -> str:
    return name.lower().strip()


_INTERPRETERS = re.compile(r"^(python[\d.]*|perl|node|ruby|bash|sh|dash|java|wine|wine64|mono|php)$")
_NEVER_MINER = {"bash", "sh", "zsh", "fish", "dash", "sudo", "doas", "timeout", "grep", "rg", "less", "cat",
                "vim", "nvim", "nano", "code", "claude", "codex", "tmux", "screen", "ssh", "git", "vigia"}


def detect_miner(name: str, exe: str, cmdline: list[str]) -> tuple[Miner | None, list[str]]:
    """Devuelve el minero detectado (si lo hay) y los motivos de la detección."""
    reasons: list[str] = []
    base = _base(name)
    if base in _NEVER_MINER or (exe and _base(exe.rsplit("/", 1)[-1]) in _NEVER_MINER):
        return None, reasons
    candidates = [base]
    if exe:
        candidates.append(_base(exe.rsplit("/", 1)[-1]))
    if cmdline:
        first = _base(cmdline[0].rsplit("/", 1)[-1])
        candidates.append(first)
        if _INTERPRETERS.match(first) or _INTERPRETERS.match(base):
            script = next((a for a in cmdline[1:] if not a.startswith("-")), "")
            if script:
                candidates.append(_base(script.rsplit("/", 1)[-1]))
    miner = None
    for c in candidates:
        c2 = c.removesuffix(".exe").removesuffix(".py").removesuffix(".sh")
        if c2 in MINERS:
            miner = MINERS[c2]
            reasons.append(f"El programa se llama «{c2}», un minero de criptomonedas conocido.")
            break
    # Las pistas solo cuentan si aparecen como argumentos sueltos (no dentro de un guion de shell).
    for arg in cmdline[1:]:
        if len(arg) > 300 or "\n" in arg:
            continue
        m = MINER_CMDLINE_HINTS.search(arg)
        if m:
            reasons.append(f"Su línea de órdenes contiene «{m.group(0).strip()}», típico de la minería de criptomonedas.")
            if miner is None:
                miner = Miner("Minero de criptomonedas (no identificado)", "Desconocida", True, True, True, "generic")
            break
    return miner, reasons


def translate_terms(cmdline: list[str]) -> list[tuple[str, str]]:
    """Convierte los argumentos técnicos en pares (término, traducción)."""
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    args = cmdline[1:] if cmdline else []
    for i, arg in enumerate(args):
        key, _, value = arg.partition("=")
        for rx, meaning in TERMS:
            if rx.search(arg) or rx.search(key):
                text = meaning
                nxt = value or (args[i + 1] if i + 1 < len(args) and not args[i + 1].startswith("-") else "")
                if key in ("-a", "--algo", "--algorithm") and nxt:
                    text += f": {ALGOS.get(nxt.lower(), nxt)}"
                elif nxt and key in ("-t", "--threads", "--cpu-threads", "--donate-level", "--coin"):
                    text += f": {nxt}"
                label = arg if not nxt or value else f"{arg} {nxt}"
                if label not in seen:
                    seen.add(label)
                    out.append((label, text))
                break
        else:
            if "://" in arg and arg.lower().startswith("stratum"):
                continue
    for arg in args:
        for rx, meaning in TERMS[:2]:
            if rx.search(arg) and arg not in seen:
                seen.add(arg)
                out.append((arg, meaning))
    return out


def describe(name: str, exe: str, cmdline: list[str], *, kernel_thread: bool,
             desktop_lookup=None) -> Description:
    miner, reasons = detect_miner(name, exe, cmdline)
    if miner:
        backends = []
        if miner.cpu:
            backends.append("el procesador (CPU)")
        if miner.cuda or miner.opencl:
            backends.append("la tarjeta gráfica (GPU)")
        return Description(
            miner.friendly,
            "Programa que usa la potencia de tu ordenador para crear (minar) criptomonedas "
            f"— {miner.coins}. Consume mucha energía y calor. Puede funcionar con "
            + " o con ".join(backends) + ".",
            "mineria", gpu_capable=miner.cuda or miner.opencl, kind="minero",
            miner=miner, miner_reasons=reasons, source="minería")

    keys = [name]
    if exe:
        keys.append(exe.rsplit("/", 1)[-1])
    if cmdline:
        keys.append(cmdline[0].rsplit("/", 1)[-1])
    for k in keys:
        for cand in (k, k.lower()):
            if cand in CATALOG:
                e = CATALOG[cand]
                return Description(e.friendly, e.description, e.category, e.gpu_capable, e.protected, e.kind)
    low = name.lower()
    for rx, e in PATTERNS:
        if rx.search(low):
            return Description(e.friendly, e.description, e.category, e.gpu_capable, e.protected, e.kind, source="patrón")
    if kernel_thread:
        return Description("Tarea interna del núcleo", "Trabajo interno de Linux. Funciona solo y no debe tocarse.",
                           "nucleo", protected=True, source="núcleo")
    if desktop_lookup is not None:
        d = desktop_lookup(keys)
        if d is not None:
            return Description(d.name, d.comment or "Aplicación instalada en tu equipo.", d.category,
                               gpu_capable=True, kind=d.kind, source="lanzador")
    if "--type=" in " ".join(cmdline[1:3]):
        return Description(f"Componente de {name}", "Parte interna de una aplicación basada en Chromium/Electron.",
                           "aplicacion", gpu_capable=True, kind="chromium", source="heurística")
    if low.endswith("d") and len(low) > 3 and not low.endswith("ed"):
        return Description(f"Servicio «{name}»", "Programa de fondo (servicio) que funciona sin ventana.",
                           "sistema", source="heurística")
    return Description(name, "Programa sin descripción en el catálogo de Vigía.", "desconocido",
                       gpu_capable=True, source="desconocido")
