# Runbook: qué hacer cuando haya acceso al servidor de la universidad

Contexto: las mediciones que van al paper se toman en el servidor (exclusivo para la autora), no en la
laptop (CPU híbrido 2P+8E, WSL, throttling). Este documento sirve de guion para cualquier agente o persona
que reciba acceso. Spec madre: `odd/tasks/bwt-dc-entrega2-fix.md` (T0, T9b, T10a, T11). Dependencia: no
medir nada hasta que `./bwt check` pase (T1–T5, T3c) **en el servidor**.

## Paso 1 — Inventario (solo lectura, sin sudo)

Ejecutar en el servidor y guardar la salida **completa** en `bwt-dc/results/server_env.txt`:

```bash
{ date -Is; hostname; echo "--- cpu";  lscpu; echo "--- nproc"; nproc;
  echo "--- mem"; free -g;
  echo "--- numa"; numactl -H 2>&1;
  echo "--- cgroup"; cat /sys/fs/cgroup/cpu.max /sys/fs/cgroup/memory.max 2>&1;
  echo "--- compilador"; g++ --version | head -1; echo '#include <omp.h>' | g++ -fopenmp -x c++ -fsyntax-only - && echo "openmp ok";
  echo "--- frecuencia"; cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor 2>&1;
  echo "--- thp"; cat /sys/kernel/mm/transparent_hugepage/enabled 2>&1;
  echo "--- carga"; uptime; ps -eo pid,user,pcpu,pmem,comm --sort=-pcpu | head -8; } 2>&1 | tee bwt-dc/results/server_env.txt
```

Reglas: no cambiar ajustes del sistema (governor, THP, límites), no usar sudo, no instalar nada global sin
preguntar. Si falta `numactl`, `lscpu` o `g++`, anotarlo y preguntar a la autora.

## Paso 2 — Interpretar la salida (tabla de decisiones)

| Dato | Cómo se obtiene | Qué decide |
|------|-----------------|-----------|
| Núcleos físicos | `Core(s) per socket` × `Socket(s)` de `lscpu`; si `cpu.max` de cgroup es menor, manda el cgroup | `P_LIST` = potencias de 2 hasta ese número + el número exacto; los hilos SMT (`Thread(s) per core` > 1) van en un punto aparte y declarado |
| Nodos NUMA | `numactl -H` | Si hay > 1 nodo: experimento principal en **un** nodo (`numactl --cpunodebind=0 --membind=0`, P ≤ núcleos del nodo); corrida aparte con `--interleave=all` para cuantificar NUMA |
| RAM disponible | `min(free -g "available", memory.max)` | Tamaño máximo de n ≈ `0.85 × RAM_bytes / 28`. Medido en esta spec: 26.4–27.8 B/carácter (E17, E18); `par` ≈ `dc` |
| Compilador | `g++ --version` | Se requiere **GCC ≥ 9** (taskloop y `default(none)` con `const`); recomendado ≥ 11. Si es menor: parar y preguntar |
| Governor / THP | los dos `cat` | Solo registrar en el paper; no modificar |
| Carga previa | `uptime`, `ps` | Aunque el acceso sea exclusivo, registrar procesos ajenos; si hay carga > 10 % de los núcleos, avisar |

## Paso 3 — Preparar, compilar y verificar

1. Clonar el repo en el servidor en el commit de T6 (hash registrado). **Compilar allí**
   (`cd bwt-dc && make bwt`): un binario con `-march=native` hecho en la laptop puede dar
   "illegal instruction".
2. Traer los datos sin cambiar el contenido: `scp` de `data/dna` (385 MB) y luego
   `./gen_datasets.sh data/dna`. Guardar `sha256sum data/dna*` en `server_env.txt`.
3. `./bwt check` debe terminar en ALL OK con los núcleos reales del servidor, y `./bwt verify
   data/dna_10M` (T3c) debe dar OK para `dc` y `par`. Si algo falla: **detenerse y reportar**,
   no medir.

## Paso 4 — Calibración y presupuesto (T10a)

1. Una corrida de calibración: `/usr/bin/time -f '%e s %M KB' ./bwt run dc data/dna_10M`. En la
   laptop dio ≈ 5–7 s para 10M; escalar linealmente con un factor ~1.2 por el `log n` para estimar
   cada tamaño (referencia laptop: 50M ≈ 37 s, 193M ≈ 228 s, 403M ≈ 452 s).
2. Rellenar en `BENCH.md` la tabla de T10a: tamaño real en bytes, σ, RAM estimada, repeticiones
   (10M ≥ 7, 50M ≥ 5, ≥ 100M = 3), duración estimada por configuración y suma total.
3. Pedir confirmación a la autora antes de lanzar cualquier tanda que supere ~1 h acumulada.

## Paso 5 — Reglas para ejecutar las mediciones

- Lanzar con `nohup` o `tmux`/`screen`, nunca en una sesión que muera con el cierre del terminal ni con
  una herramienta que tenga timeout (el límite de 600 s ya existe en este entorno).
- Una sola medición a la vez; fijar núcleos con `taskset -c` / `numactl` como indica T9b; registrar
  `loadavg` y `cpu_util` por corrida; intercalar las configuraciones A/B/C entre repeticiones.
- Distinguir en cualquier fallo "OOM", "kill por tiempo" y "error del programa" (`dmesg` si hay
  permiso; si no, `/usr/bin/time` y el código de salida).
- Los resultados se guardan en `bwt-dc/results/server/` con el hash del commit en el nombre; nunca se
  mezclan con datos de la laptop.

## Qué pedir a la autora si falta algo

Una sola pregunta por vez: (1) cuenta/ruta de acceso, (2) política de uso y duración máxima de la
reserva, (3) versión de `g++` si es < 9, (4) permiso para ejecutar tandas largas.
