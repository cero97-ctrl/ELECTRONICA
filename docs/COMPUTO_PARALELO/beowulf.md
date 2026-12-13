# Historial Completo de Conversaciones y Registro Técnico: Clúster Beowulf X99 & Servidor de IA Qwen 4

Este documento reúne el registro cronológico exhaustivo de todas las consultas, arquitecturas, comandos de consola, guías técnicas y código fuente desarrollados a lo largo de las sesiones de trabajo para la construcción y operación del **Clúster Beowulf basado en hardware X99/Xeon** y su integración con el **Servidor de IA Qwen 4 de 35B**.

--- 

## 📋 Índice de Conversaciones y Artefactos en Studio

1. [Cálculo de Memoria RAM DDR4 ECC en Quad-Channel (256 GB)](#1-cálculo-de-memoria-ram-ddr4-ecc-en-quad-channel-256-gb)
2. [Lista de Verificación de Hardware (Nodo Maestro)](#2-lista-de-verificación-de-hardware-nodo-maestro)
3. [Guía de Configuración del Nodo Maestro desde Cero](#3-guía-de-configuración-del-nodo-maestro-desde-cero)
4. [Evaluación de Requerimientos de GPU](#4-evaluación-de-requerimientos-de-gpu)
5. [Optimización de Compilación e Inferencia en CPU Xeon (`ik_llama.cpp`)](#5-optimización-de-compilación-e-inferencia-en-cpu-xeon-ik_llamacpp)
6. [Servicio de Arranque Automático Systemd](#6-servicio-de-arranque-automático-systemd)
7. [Pruebas de Inferencia Distribuida con Python (`mpi4py`)](#7-pruebas-de-inferencia-distribuida-con-python-mpi4py)
8. [Pruebas Distribuidas en C Nativo con OpenMPI y libcurl](#8-pruebas-distribuidas-en-c-nativo-con-openmpi-y-libcurl)
9. [Herramientas de Administración del Clúster Beowulf](#9-herramientas-de-administración-del-clúster-beowulf)
10. [Administración Paralela con ClusterShell (`clush`)](#10-administración-paralela-con-clustershell-clush)
11. [Montaje Automático de Almacenamiento NFS (`/etc/fstab`)](#11-montaje-automático-de-almacenamiento-nfs-etcfstab)
12. [Script Bash de Diagnóstico e Inspección Integral](#12-script-bash-de-diagnóstico-e-inspección-integral)
13. [Monitoreo Automatizado vía Tareas Programadas (Cron)](#13-monitoreo-automatizado-vía-tareas-programadas-cron)
14. [Rotación y Depuración de Registros de Log (`logrotate`)](#14-rotación-y-depuración-de-registros-de-log-logrotate)
15. [Mapa Mental del Clúster Beowulf y Artefactos de Studio](#15-mapa-mental-del-clúster-beowulf-y-artefactos-de-studio)
16. [Presupuesto Estimado en Amazon (USD) y Documento PDF en LaTeX](#16-presupuesto-estimado-en-amazon-usd-y-documento-pdf-en-latex)
17. [Interfaz Gráfica Web de Chat (Estilo DeepSeek / ChatGPT)](#17-interfaz-gráfica-web-de-chat-estilo-deepseek--chatgpt)
18. [Despliegue de Interfaz Web con Docker Compose](#18-despliegue-de-interfaz-web-con-docker-compose)
19. [Soporte para Análisis RAG de Documentos PDF (Qdrant Vector DB)](#19-soporte-para-análisis-rag-de-documentos-pdf-qdrant-vector-db)
20. [Pruebas de RAG desde Consola (Python, curl y LangChain)](#20-pruebas-de-rag-desde-consola-python-curl-y-langchain)
21. [Registro Completo de Artefactos Generados en Studio](#21-registro-completo-de-artefactos-generados-en-studio)

--- 

## 1. Cálculo de Memoria RAM DDR4 ECC en Quad-Channel (256 GB)

**Consulta:**  
*¿Cómo calcular la configuración de módulos RAM DDR4 ECC adecuada para alcanzar los 256 GB necesarios en el nodo maestro sin perder el modo Quad-Channel?*

**Respuesta y Solución:**  
Para mantener activa la arquitectura **Quad-Channel** de la plataforma X99 y procesadores Intel Xeon, la configuración exacta depende del número de ranuras (DIMM slots) de la placa base:

* **Opción 1: Placa base X99 con 8 ranuras RAM (Recomendada)**  
  * **Configuración**: 8 módulos de 32 GB DDR4 ECC Registered (RDIMM).
  * **Distribución por canales**: Canal A (2x32GB), Canal B (2x32GB), Canal C (2x32GB), Canal D (2x32GB).
  * **Frecuencias**: DDR4-2400 MT/s (PC4-19200R) para Xeon v4 / DDR4-2133 MT/s (PC4-17000R) para Xeon v3.
  * **Ancho de banda teórico**: ~76,8 GB/s a 2400 MT/s.

* **Opción 2: Placa base X99 con 4 ranuras RAM (mATX)**  
  * **Configuración**: 4 módulos de 64 GB DDR4 ECC LRDIMM (Load-Reduced DIMM).

--- 

## 2. Lista de Verificación de Hardware (Nodo Maestro)

**Consulta:**  
*Arma una lista de verificación de componentes (placa base, disipador y fuente) para ensamblar este nodo maestro.*

**Respuesta y Solución:**  
* **Placa Base**: Formato ATX o E-ATX con 8 ranuras DIMM DDR4 ECC RDIMM, Socket LGA 2011-3 y puerto M.2 NVMe.
* **Procesador**: Intel Xeon E5-2690 v4 (14 núcleos / 28 hilos, TDP 135W).
* **Memoria RAM**: 8 x 32 GB DDR4 ECC RDIMM 2400 MT/s.
* **Disipador CPU**: Torre Dual Fan compatible con socket LGA 2011-3 con capacidad TDP >= 160W.
* **Fuente de Poder**: 600W a 750W con certificación 80 PLUS Bronze/Gold y 2 conectores EPS 8-pin.
* **Almacenamiento**: SSD NVMe M.2 de 1 TB o 2 TB.
* **GPU Auxiliar**: GPU pasiva/básica (GT 710, GT 1030 o Quadro K620) para salida gráfica de inicialización.
* **Chasis**: Caja Mid-Tower/Full-Tower con flujo de aire optimizado para VRM y memorias RAM.

--- 

## 3. Guía de Configuración del Nodo Maestro desde Cero

**Consulta:**  
*Redacta la guía con los comandos exactos de consola para configurar el nodo maestro desde cero.*

**Respuesta y Solución:**  
Se redactó la guía técnica paso a paso cubriendo la asignación de dirección IP estática en Netplan, configuración de SSH con claves públicas/privadas sin contraseña, usuario unificado `mpiuser`, exportación de sistema de archivos compartido NFS (`/etc/exports`), orquestación OpenMPI y compilación con optimizaciones AVX2/FMA.

* **Artefacto publicado en Studio**: `Guía de Configuración del Nodo Maestro X99 / Xeon desde Cero` (`guia-configuracion-nodo-maestro-x99.tailored-report.md`).

--- 

## 4. Evaluación de Requerimientos de GPU

**Consulta:**  
*Veo que no es necesario una GPU para el nodo principal.*

**Respuesta y Solución:**  
Confirmado. En modelos de lenguaje ejecutable bajo arquitectura **Mixture of Experts (MoE/A3B)** como Qwen 4, el factor limitante es el ancho de banda y la capacidad de la memoria RAM:
1. **Ancho de banda Quad-Channel**: Entrega ~77 GB/s de tasa de transferencia.
2. **Activación de parámetros reducida**: Para generar cada token solo se activan ~3.000 millones de parámetros de los 35.000 millones totales, permitiendo velocidades de 10 a 11 tokens/segundo en precisión FP16 directamente en la memoria RAM.

--- 

## 5. Optimización de Compilación e Inferencia en CPU Xeon (`ik_llama.cpp`)

**Consulta:**  
*Ajusta los parámetros de compilación de `ik_llama.cpp` para aprovechar al máximo los hilos y las instrucciones AVX2 de tu procesador Xeon.*

**Respuesta y Solución:**  
* **Comando de compilación CMake**:
  ```bash
  mkdir -p build && cd build
  cmake .. -DCMAKE_BUILD_TYPE=Release -DGGML_AVX2=ON -DGGML_FMA=ON -DGGML_F16C=ON -DGGML_AVX=ON -DGGML_AVX512=OFF -DCMAKE_C_FLAGS="-O3 -march=native -mtune=native" -DCMAKE_CXX_FLAGS="-O3 -march=native -mtune=native"
  make -j$(nproc)
  ```
* **Afinidad de hilos**: Limitar la ejecución a los 14 núcleos físicos (`OMP_NUM_THREADS=14` y `GOMP_CPU_AFFINITY="0-13"`).
* **Ejecución del servidor API**:
  ```bash
  ./bin/llama-server -m /home/mpiuser/models/qwen4_35b_q4.gguf --host 0.0.0.0 --port 8080 -t 14 -tb 14 -c 4096 --cont-batching --mlock
  ```

--- 

## 6. Servicio de Arranque Automático Systemd

**Consulta:**  
*Crea un script bash de arranque automático en el nodo maestro para que inicie este servicio de API optimizado al encender el servidor.*

**Respuesta y Solución:**  
Se generó el script envolvente bash y la plantilla de servicio de Systemd.

* **Artefactos publicados en Studio**:
  * `iniciar-servicio-ia-x99.sh`
  * `llama-server.service` 

--- 

## 7. Pruebas de Inferencia Distribuida con Python (`mpi4py`)

**Consulta:**  
*Redacta un pequeño script de prueba en Python usando `mpi4py` para verificar desde un nodo trabajador de 4 GB que la API del maestro responde correctamente durante la ejecución distribuida.*

**Respuesta y Solución:**  
Se desarrolló el script `test_mpi_ia.py` que utiliza `urllib.request` (sin dependencias pesadas) para consultar la API HTTP en el nodo maestro y consolidar los resultados de los rangos MPI mediante `comm.gather()`.

--- 

## 8. Pruebas Distribuidas en C Nativo con OpenMPI y libcurl

**Consulta:**  
*Redacta un script en C con OpenMPI si prefieres realizar las pruebas en lenguaje nativo compilado.*

**Respuesta y Solución:**  
Se implementó en C nativo con `mpi.h` y `curl/curl.h`, logrando una huella de memoria inferior a 10 MB por proceso en los nodos trabajadores de 4 GB.

* **Artefacto publicado en Studio**: `test_mpi_ia.c`
* **Compilación**: `mpicc -O2 /home/mpiuser/test_mpi_ia.c -lcurl -o /home/mpiuser/test_mpi_ia_c`

--- 

## 9. Herramientas de Administración del Clúster Beowulf

**Consulta:**  
*¿Qué puedo usar para administrar el clúster Beowulf?*

**Respuesta y Solución:**  
* **Gestión paralela de comandos**: ClusterShell (`clush`), Terminator / Tilix.
* **Gestores de colas y tareas**: Slurm, PBS, Hydra Process Manager (MPICH).
* **Kits HPC integrados**: Rocks Cluster, Scyld ClusterWare, Warewulf, xCAT.
* **Red y Almacenamiento**: OpenSSH, NFS (`nfs-kernel-server`), `nmcli`, `htop`, `lm-sensors`.

--- 

## 10. Administración Paralela con ClusterShell (`clush`)

**Consulta:**  
*Prepara la guía con los comandos para instalar `ClusterShell` (`clush`) y dejar configurado el control masivo de los nodos desde tu nodo maestro.*

**Respuesta y Solución:**  
Se elaboró la guía completa con la instalación de ClusterShell y la definición de grupos de nodos en `/etc/clustershell/groups.d/local.cfg`.

* **Artefacto publicado en Studio**: `guia-clustershell-clush.md`

--- 

## 11. Montaje Automático de Almacenamiento NFS (`/etc/fstab`)

**Consulta:**  
*Redacta el archivo de montaje automático `/etc/fstab` para que los nodos trabajadores reconozcan el almacenamiento NFS al iniciar el sistema.*

**Respuesta y Solución:**  
* **Línea de montaje**:
  ```fstab
  master:/home/mpiuser  /home/mpiuser  nfs  defaults,_netdev,nofail,bg,intr  0  0
  ```
* **Artefacto publicado en Studio**: `fstab-nodos-trabajadores.txt`

--- 

## 12. Script Bash de Diagnóstico e Inspección Integral

**Consulta:**  
*Prepara un script bash de verificación integral del clúster que compruebe la red, las temperaturas, los montajes NFS y la API de IA de una sola vez.*

**Respuesta y Solución:**  
Se creó un script automatizado que realiza el testeo secuencial de red, montajes de archivos, estado del puerto de la API de IA y lectura de sensores térmicos de CPU.

* **Artefacto publicado en Studio**: `verificar-cluster-beowulf.sh`

--- 

## 13. Monitoreo Automatizado vía Tareas Programadas (Cron)

**Consulta:**  
*Configura una tarea programada (cron job) para que guarde un historial diario del estado del clúster y te avise si algún nodo pierde conectividad o eleva su temperatura.*

**Respuesta y Solución:**  
Se desarrolló el script de escaneo con umbral térmico fijado en 80 °C y reporte automático en `/var/log/beowulf-cluster-alertas.log`.

* **Artefactos publicados en Studio**:
  * `monitoreo-cron-cluster.sh` 
  * `guia-cron-historial-alertas.md`

--- 

## 14. Rotación y Depuración de Registros de Log (`logrotate`)

**Consulta:**  
*Añade la configuración de logrotate para evitar que los archivos de registros crezcan indefinidamente con el paso de los meses.*

**Respuesta y Solución:**  
Se redactó la configuración de rotación semanal manteniendo 12 semanas de historial comprimido `.gz`.

* **Artefacto publicado en Studio**: `logrotate-beowulf-cluster.conf`

--- 

## 15. Mapa Mental del Clúster Beowulf y Artefactos de Studio

**Consulta:**  
*Genera un mapa mental para recorrer gráficamente todas las conversaciones y en donde menciones los artefactos que creaste en el panel Studio.*

**Respuesta y Solución:**  
Se generó el artefacto interactivo de mapa mental en el panel Studio.

* **Artefacto publicado en Studio**: `Clúster Beowulf X99 con Servidor de IA Qwen 4 y Artefactos Studio` (Mind Map).

--- 

## 16. Presupuesto Estimado en Amazon (USD) y Documento PDF en LaTeX

**Consulta:**  
*¿Podrías hacer una exploración en Amazon.com para saber el costo en dólares del hardware necesario para implementar el nodo maestro y servidor IA? Vacía tu respuesta en un archivo en formato LaTeX y compílalo para obtener el PDF.*

**Respuesta y Solución:**  
Se calculó un presupuesto promedio de **~$770 USD** ($635 - $925 USD) y se compiló el documento PDF mediante `pdflatex`.

* **Desglose de costos**:
  * Memoria RAM (256 GB DDR4 ECC 8x32GB): **~$300 USD**
  * Placa Base X99 ATX (8 Ranuras): **~$110 USD**
  * SSD NVMe 2 TB: **~$105 USD**
  * Fuente de Poder 750W 80+ Gold: **~$85 USD**
  * Chasis ATX: **~$70 USD**
  * GPU Auxiliar (GT 710/1030): **~$40 USD**
  * Disipador CPU Dual Fan: **~$35 USD**
  * CPU Intel Xeon E5-2690 v4: **~$25 USD**
* **Artefacto publicado en Studio**: `presupuesto_nodo_maestro_x99.pdf`

--- 

## 17. Interfaz Gráfica Web de Chat (Estilo DeepSeek / ChatGPT)

**Consulta:**  
*¿Podré interactuar con la IA Qwen 4 instalado en el nodo maestro a través de una página web con su ventana de chat tal como lo hace DeepSeek, y otros LLMs?*

**Respuesta y Solución:**  
Confirmado. Existen 3 alternativas de interfaz web:
1. Interfaz nativa web de `llama-server` (puerto 8080).
2. Open WebUI (plataforma completa estilo ChatGPT/DeepSeek con historial y soporte multiusuario).
3. Clientes de escritorio o aplicaciones móviles (Chatbox, TypingMind) conectados vía API OpenAI.

--- 

## 18. Despliegue de Interfaz Web con Docker Compose

**Consulta:**  
*Redacta un archivo de composición de Docker (`docker-compose.yml`) para desplegar Open WebUI en un par de clics dentro del nodo maestro.*

**Respuesta y Solución:**  
Se configuró el archivo Docker Compose vinculando el puerto `3000` con la API del nodo maestro.

* **Artefacto publicado en Studio**: `docker-compose.yml`

--- 

## 19. Soporte para Análisis RAG de Documentos PDF (Qdrant Vector DB)

**Consulta:**  
*Agrega soporte para análisis y lectura de archivos PDF (RAG) integrando un contenedor vectorial ligero al `docker-compose.yml` para hacerle preguntas directas a mis propios documentos.*

**Respuesta y Solución:**  
Se integró la base de datos vectorial **Qdrant** (`v1.9.2`) y el motor de embeddings `all-MiniLM-L6-v2`.

* **Artefacto publicado en Studio**: `docker-compose-v2.yml`

--- 

## 20. Pruebas de RAG desde Consola (Python, curl y LangChain)

**Consulta:**  
*Redacta un script en Python para hacer pruebas de RAG desde consola mediante `curl` o `langchain` antes de usar la interfaz web.*

**Respuesta y Solución:**  
Se entregó el script autónomo `test_rag_console.py` junto con comandos `curl` e integración de `LangChain`.

* **Artefacto publicado en Studio**: `test_rag_console.py`

--- 

## 21. Registro Completo de Artefactos Generados en Studio

A continuación se resume la lista completa de artefactos creados y publicados en el panel **Studio** para este proyecto:

| Nombre del Artefacto | Tipo de Archivo | Descripción / Función |
| :--- | :--- | :--- |
| `beowulf.md` | Documento Markdown | **Registro completo e integral de todas las conversaciones y códigos.** |
| `Guía de Configuración del Nodo Maestro X99...` | Reporte | Manual detallado de instalación del nodo maestro desde cero. |
| `presupuesto_nodo_maestro_x99.pdf` | Documento PDF | Informe de costos estimado en Amazon USD compilado en LaTeX. |
| `docker-compose-v2.yml` | Archivo YAML | Configuración de Docker para Open WebUI con base vectorial Qdrant (RAG). |
| `docker-compose.yml` | Archivo YAML | Configuración básica de Docker para Open WebUI. |
| `test_rag_console.py` | Script Python | Prueba de consulta RAG desde consola sin dependencias externas. |
| `test_mpi_ia.c` | Código C | Test de comunicación MPI y consulta HTTP a la API de IA en C nativo. |
| `test_mpi_ia.py` | Script Python | Test de comunicación MPI y consulta HTTP a la API en Python (`mpi4py`). |
| `monitoreo-cron-cluster.sh` | Script Bash | Script de monitoreo automático de red, alertas térmicas y API para cron. |
| `guia-cron-historial-alertas.md` | Documento Markdown | Manual de instalación de tareas programadas (cron) y lectura de logs. |
| `logrotate-beowulf-cluster.conf` | Configuración | Reglas de rotación y compresión de archivos de registro (logrotate). |
| `verificar-cluster-beowulf.sh` | Script Bash | Diagnóstico integral en un solo paso (red, NFS, API IA y temperaturas). |
| `guia-clustershell-clush.md` | Documento Markdown | Guía de administración masiva de nodos con ClusterShell (`clush`). |
| `iniciar-servicio-ia-x99.sh` | Script Bash | Script ejecutable de inicio para la API optimizada de Qwen 4. |
| `llama-server.service` | Servicio Systemd | Plantilla de servicio para el arranque automático de la API al encender el servidor. |
| `fstab-nodos-trabajadores.txt` | Configuración | Configuración de montaje automático de discos NFS para `/etc/fstab`. |
| `Clúster Beowulf X99...` | Mapa Mental | Mapa conceptual interactivo de la arquitectura del clúster y sus componentes. |

--- 
*Fin del registro de documentación técnica.*
