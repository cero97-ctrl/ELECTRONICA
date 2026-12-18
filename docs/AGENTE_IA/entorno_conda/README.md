# Manifiestos de entornos Anaconda/Conda (migración)

Instantánea del entorno de trabajo al **2026-12-18** para reconstruir las
instalaciones en otra PC sin copiar binarios (los entornos suman ~9 GB y la
caché `anaconda3/pkgs` ~6,9 GB, ambos descartables).

## Archivos

| Entorno | Python | Manifiesto conda | Paquetes pip |
|---|---:|---|---|
| `elect_env` (ELECTRONICA) | 3.10.20 | `elect_env.yml` | `elect_env_requirements.txt` |
| `IA` | 3.11.14 | `IA.yml` | `IA_requirements.txt` |
| `agro_env` | 3.10.19 | `agro_env.yml` | `agro_env_requirements.txt` |
| `bio_env` | 3.11.15 | `bio_env.yml` | `bio_env_requirements.txt` |

Los `.yml` se generaron con `conda env export -n <env> --no-builds` (sin la
línea `prefix`, para que no dependan de `/home/cero/anaconda3`). Los
`*_requirements.txt` son el `pip freeze` del Python de cada entorno. No
contienen credenciales ni datos personales.

Anaconda base no necesita manifiesto: se reinstala desde su instalador o
Miniconda, y `~/.condarc` no existe en esta máquina.

## Restaurar en la PC nueva

1. Instalar Anaconda/Miniconda en la ruta deseada.
2. Crear el entorno de ELECTRONICA:

   ```bash
   conda env create -f elect_env.yml
   conda activate elect_env
   # Si el bloque `pip:` del yml fallara o se quiera reinstalar aparte:
   pip install -r elect_env_requirements.txt
   ```

3. Repetir para `IA`, `agro_env` o `bio_env` solo si se van a usar.
4. Verificar desde la raíz del repo:

   ```bash
   python --version
   python -c "import yaml, psutil, chromadb, langchain, torch, google.genai"
   ```

## Notas

- `requirements.txt` de la raíz del repo es mínimo (`psutil`, `PyYAML`); la
  receta completa de ELECTRONICA es `elect_env.yml` +
  `elect_env_requirements.txt`.
- `elect_env.yml` ya incluye la sección `pip:` con los paquetes pip fijados;
  el `requirements` aparte sirve para reinstalar o auditar solo Python.
- PyTorch y sus dependencias CUDA hacen que `elect_env` ocupe ~5,6 GB; si la
  PC nueva no tiene GPU compatible, instalar la variante CPU de PyTorch.
