# Proyecto de Software: BarberFlow OS

**Asignatura:** Introducción a la Gestión de Proyectos de Software (Código 750031C)
**Rol:** Lead Project Manager, Scrum Master y Principal Software Architect

---

## SECCIÓN 1: FICHAS DE IDENTIFICACIÓN Y MODELO DE NEGOCIO

* **Nombre de la Empresa Desarrolladora:** BarberFlow Technologies
* **Nombre del Proyecto / SaaS:** **BarberFlow OS**
* **Planteamiento del Problema:** Las barberías modernas enfrentan una fuga de ingresos crítica debido a los *no-shows* (citas a las que el cliente no asiste), gestión caótica a través de WhatsApp que deriva en cruces de horarios, cálculo manual propenso a errores para las comisiones de los barberos (dependiendo del tipo de servicio), y un nulo seguimiento del ciclo de vida del cliente (fidelización).
* **Propuesta de Valor:** BarberFlow OS es una plataforma B2B integral que automatiza el ciclo operativo de la barbería. Reduce el ausentismo mediante inteligencia predictiva, garantiza el cálculo milimétrico y transparente de comisiones en tiempo real, y centraliza el agendamiento y el punto de venta (POS) en una única interfaz unificada de alta disponibilidad.
* **Cliente Objetivo:** Barberías de segmento medio-alto y cadenas emergentes (entre 3 y 15 barberos por sucursal).
* **Integrantes del Equipo (6 Roles):**

  1. **Scrum Master / Lead Full-Stack Developer (Brandon Stiven Jiménez Romero):** Garante de la metodología ágil, eliminación de bloqueos, gestión de tableros Jira/Notion y desarrollo transversal Full-Stack (React 19 / Django 5).
  2. **Product Owner / Frontend Specialist (Daniel Escobar Bahoz):** Interfaz con el cliente (stakeholders), definición y priorización del Backlog, y desarrollo de interfaces de usuario responsivas en React 19 / Tailwind CSS v4.
  3. **Tech Lead / Full-Stack Developer (Reinel Fabián Vargas Méndez):** Diseño de arquitectura (API REST en Django 5 DRF, bases de datos relacionales PostgreSQL/Supabase), revisión de PRs y desarrollo Full-Stack.
  4. **QA Engineer & DevOps Specialist (Esteban Rivera González):** Diseño de pruebas automatizadas (unitarias e integración con Pytest-Django y Vitest), pipelines de CI/CD en GitHub Actions, Dockerización y despliegue en Render/Vercel.
  5. **UI/UX Designer & Data Analyst (Jose Otoniel Henao Montes):** Prototipado interactivo en Figma, maquetación UI con Tailwind v4 / Shadcn y diseño/entrenamiento del modelo predictivo *SmartGuard* utilizando Python (`scikit-learn` / `pandas`).
  6. **Backend Developer (Cristhian Felipe Ramirez Marulanda):** Implementación de endpoints en Django 5 (DRF), lógica de negocio del POS, comisiones y caja (Épica 3) y pruebas con Pytest-Django.

---

## SECCIÓN 2: ESTRUCTURA DE ÉPICAS Y BACKLOG PARA JIRA (20 HUs)

El esfuerzo total estimado es de **exactamente 240 horas** distribuidas en el equipo.

### ÉPICA 1: Gestión Centralizada de Agenda y Citas (60 Horas)

* **HU-01: Visualización de disponibilidad en tiempo real** (10h)

  * *Narrativa:* Como Cliente, quiero ver el calendario de disponibilidad de mi barbero preferido, para elegir un horario que se ajuste a mi día.
  * *Criterios de Aceptación:*

    * **Dado** que un cliente selecciona un barbero, **Cuando** carga la vista de calendario, **Entonces** el sistema debe mostrar únicamente los bloques de 30/60 minutos disponibles del mes en curso, bloqueando descansos y citas previas.
* **HU-02: Creación de reserva de servicio** (14h)

  * *Narrativa:* Como Cliente, quiero reservar una cita seleccionando el servicio y el barbero, para asegurar mi atención sin llamar al local.
  * *Criterios de Aceptación:*

    * **Dado** que el cliente ha seleccionado un horario válido, **Cuando** confirma la cita y acepta las políticas, **Entonces** el sistema registra la reserva en estado "Pendiente" y bloquea el espacio en la base de datos concurrente.
* **HU-03: Cancelación y reprogramación de citas** (12h)

  * *Narrativa:* Como Cliente, quiero poder cancelar o cambiar la hora de mi cita desde mi perfil, para gestionar imprevistos sin penalización.
  * *Criterios de Aceptación:*

    * **Dado** que el cliente tiene una cita activa, **Cuando** selecciona "Reprogramar" con más de 12 horas de antelación, **Entonces** el sistema libera el slot anterior y reserva el nuevo horario exitosamente.
* **HU-04: Sincronización de bloqueos de agenda por el Administrador** (14h)

  * *Narrativa:* Como Administrador, quiero bloquear horarios específicos de forma manual, para gestionar ausencias imprevistas del personal.
  * *Criterios de Aceptación:*

    * **Dado** que un barbero reporta incapacidad, **Cuando** el administrador bloquea su agenda del día, **Entonces** el sistema notifica a los clientes afectados y deshabilita la reserva web para ese periodo.
* **HU-05: Sistema de notificaciones transaccionales** (10h)

  * *Narrativa:* Como Cliente, quiero recibir un recordatorio de mi cita, para evitar olvidos.
  * *Criterios de Aceptación:*

    * **Dado** que faltan 24 y 2 horas para una cita confirmada, **Cuando** se ejecuta el cronjob del sistema, **Entonces** se envía un mensaje de texto/email al cliente con los detalles de la reserva.

### ÉPICA 2: Autenticación, Perfiles y Catálogo de Servicios (58 Horas)

* **HU-06: Autenticación segura de usuarios y personal** (12h)

  * *Narrativa:* Como Usuario (Cliente/Personal), quiero iniciar sesión de forma segura, para acceder a mis funcionalidades correspondientes.
  * *Criterios de Aceptación:*

    * **Dado** que un usuario ingresa credenciales válidas, **Cuando** presiona "Login", **Entonces** el sistema retorna un token JWT válido y redirige según su rol (Admin, Barbero, Cliente).
* **HU-07: Gestión del portafolio del Barbero** (10h)

  * *Narrativa:* Como Barbero, quiero actualizar mi perfil con fotos de mis cortes, para atraer más clientes a mi agenda.
  * *Criterios de Aceptación:*

    * **Dado** que el barbero accede a su perfil, **Cuando** sube una imagen (máx 5MB), **Entonces** el sistema optimiza y guarda la imagen asociándola a su galería pública.
* **HU-08: Configuración de horarios laborales de barberos** (14h)

  * *Narrativa:* Como Administrador, quiero definir los días laborables y turnos de cada barbero, para que la disponibilidad web sea precisa.
  * *Criterios de Aceptación:*

    * **Dado** que se contrata un nuevo barbero, **Cuando** el admin le asigna un turno (ej. L-V, 9am a 5pm), **Entonces** la interfaz de reservas genera slots únicamente dentro de esa franja.
* **HU-09: Control de acceso basado en roles (RBAC)** (10h)

  * *Narrativa:* Como Tech Lead, quiero restringir rutas y acciones en el sistema según el rol, para proteger los datos financieros del negocio.
  * *Criterios de Aceptación:*

    * **Dado** que un Barbero intenta acceder a la ruta `/admin/finanzas`, **Cuando** el servidor procesa la petición, **Entonces** se debe retornar un error HTTP 403 Forbidden.
* **HU-10: Mantenimiento del catálogo de servicios** (12h)

  * *Narrativa:* Como Administrador, quiero crear, editar o eliminar servicios (ej. Corte, Barba, Cejas) con sus precios, para mantener la oferta actualizada.
  * *Criterios de Aceptación:*

    * **Dado** que un administrador modifica el precio del servicio "Corte Clásico" a $25.000, **Cuando** guarda los cambios, **Entonces** las nuevas reservas reflejan el nuevo precio (sin alterar el histórico financiero).

### ÉPICA 3: Punto de Venta (POS) y Gestión Financiera (62 Horas)

* **HU-11: Módulo de Checkout y facturación de servicios** (16h)

  * *Narrativa:* Como Administrador, quiero procesar el pago de un servicio finalizado, para registrar el ingreso y liberar al barbero.
  * *Criterios de Aceptación:*

    * **Dado** que un servicio marcado como "Finalizado" es seleccionado en el POS, **Cuando** el admin procesa el pago (Efectivo/Tarjeta), **Entonces** el estado cambia a "Pagado" y se genera un recibo digital.
* **HU-12: Motor de cálculo de comisiones automatizadas** (16h)

  * *Narrativa:* Como Barbero, quiero que mis comisiones se calculen automáticamente tras cada pago, para tener control exacto de mis ingresos diarios.
  * *Criterios de Aceptación:*

    * **Dado** que el barbero tiene un % de comisión asignado (ej. 40%), **Cuando** un cliente paga un servicio de $50.000 realizado por él, **Entonces** el sistema acredita $20.000 al saldo pendiente del barbero.
* **HU-13: Historial de transacciones y auditoría** (10h)

  * *Narrativa:* Como Administrador, quiero visualizar todas las transacciones diarias, para cuadrar la caja al final del día.
  * *Criterios de Aceptación:*

    * **Dado** que el admin consulta la fecha actual, **Cuando** visualiza el panel de transacciones, **Entonces** ve un listado detallado con métodos de pago, totales y servicios asociados.
* **HU-14: Descuento de insumos por servicio** (10h)

  * *Narrativa:* Como Administrador, quiero que que ciertos servicios descuenten unidades de inventario, para evitar mermas ocultas.
  * *Criterios de Aceptación:*

    * **Dado** que el servicio "Mascarilla" requiere 1 unidad de insumo, **Cuando** se factura este servicio, **Entonces** el inventario del producto "Mascarilla Negra" se reduce en 1 unidad.
* **HU-15: Cierre de caja y liquidación de barberos** (10h)

  * *Narrativa:* Como Administrador, quiero ejecutar un cierre de caja, para emitir los pagos a los barberos y resetear la jornada financiera.
  * *Criterios de Aceptación:*

    * **Dado** que el admin hace clic en "Cerrar Caja", **Cuando** confirma la acción, **Entonces** el sistema consolida los ingresos, marca las comisiones como "Liquidadas" y genera un reporte inmutable en PDF.

### ÉPICA 4: Innovación, Fidelización y Analítica (60 Horas)

* **HU-16: Dashboard analítico para toma de decisiones** (12h)

  * *Narrativa:* Como Administrador, quiero un panel gráfico con KPIs (Servicios más vendidos, ingresos por mes, barbero más productivo), para evaluar la salud del negocio.
  * *Criterios de Aceptación:*

    * **Dado** que el admin accede al Dashboard, **Cuando** se carga la vista, **Entonces** visualiza gráficos estadísticos actualizados que cruzan los datos de los últimos 30 días.
* **HU-17: Historial de preferencias del cliente** (10h)

  * *Narrativa:* Como Barbero, quiero ver el histórico de cortes y notas de un cliente, para brindarle un servicio hiper-personalizado.
  * *Criterios de Aceptación:*

    * **Dado** que el barbero revisa el perfil del cliente, **Cuando** visualiza su historial, **Entonces** puede ver fechas anteriores, servicios tomados y leer notas internas (ej. "Alergia a la loción X").
* **HU-18: Sistema de calificación y feedback** (8h)

  * *Narrativa:* Como Cliente, quiero poder calificar de 1 a 5 estrellas el servicio recibido, para ayudar a mantener el estándar de calidad.
  * *Criterios de Aceptación:*

    * **Dado** que un servicio ha sido facturado, **Cuando** el cliente recibe el enlace web de evaluación, **Entonces** puede dejar su puntuación, la cual promediará el rating público del barbero.
* **HU-19: \[INNOVACIÓN] Motor Predictivo de No-Shows (Parte 1: Recolección y Scoring)** (16h)

  * *Narrativa:* Como Sistema, requiero perfilar a los clientes basándome en su historial de asistencia, para clasificar su riesgo de inasistencia.
  * *Criterios de Aceptación:*

    * **Dado** que un cliente intenta agendar, **Cuando** el sistema evalúa su perfil, **Entonces** calcula un `RiskScore` basado en cancelaciones tardías previas y no-shows históricos utilizando algoritmos de machine learning (`scikit-learn` / `pandas`).
* **HU-20: \[INNOVACIÓN] Motor Predictivo (Parte 2: Mitigación Activa)** (14h)

  * *Narrativa:* Como Administrador, quiero que el sistema requiera automáticamente un pago por adelantado a clientes de alto riesgo, para proteger los ingresos de la barbería.
  * *Criterios de Aceptación:*

    * **Dado** que un cliente tiene un `RiskScore` superior al 30%, **Cuando** selecciona "Confirmar Reserva", **Entonces** el sistema le exige un abono del 50% vía pasarela de pagos antes de asegurar su slot.

*(Suma Total de Horas: 60 + 58 + 62 + 60 = 240 Horas Exactas).*

---

## SECCIÓN 3: PROPUESTA DE INNOVACIÓN (DESIGN THINKING - ENTREGA 2)

**Funcionalidad Innovadora:** *SmartGuard: Algoritmo Predictivo de Riesgo de No-Shows y Cobro Dinámico (HU-19 y HU-20).*
Esta característica no es un requerimiento típico de un cliente convencional (quien suele pedir solo una "agenda web"), pero ataca directamente la mayor métrica de dolor del negocio.

**Ciclo de Design Thinking Aplicado:**

1. **Empatizar:** Mediante entrevistas contextuales a dueños de barberías, descubrimos que el 25% de las reservas web nunca se presentan, generando lucro cesante. Los barberos se frustran al estar inactivos, perdiendo el dinero que ganarían a comisión.
2. **Definir:** El problema principal no es la falta de clientes, sino la falta de "compromiso" en las reservas digitales gratuitas, combinado con el temor del dueño de exigir pagos por adelantado a *todos* los clientes y perder volumen de agendamientos.
3. **Idear:** En lugar de exigir cobros a todos, ideamos un sistema de *Scoring de Confianza*. Los clientes nuevos o con historial de inasistencias requerirán un abono de garantía (50%); los clientes VIP o recurrentes con buena reputación podrán agendar "a un solo clic" gratis.
4. **Prototipar:** Se diseñará el diagrama de flujo lógico y la interfaz (UI) utilizando Shadcn/UI y Tailwind CSS v4, donde en la pasarela de confirmación, una regla de negocio en el backend (Python 3.12 / Django 5 + DRF) verifica el historial relacional (PostgreSQL) y condicionalmente renderiza un módulo de cobro o una confirmación directa.
5. **Evaluar:** Desplegaremos este módulo en modo *Shadow* (sólo calculando el riesgo sin cobrar) durante el primer mes para calibrar los falsos positivos antes de activar el cobro forzoso y medir la reducción real del porcentaje de No-Shows frente a la retención de usuarios.

---

## SECCIÓN 4: HOJA DE RUTA POR SPRINTS (Sprints de 2 semanas)

* **Sprint 0 - Entrega 4 (Setup y Arquitectura) · en curso (trabajo inicial 9–23 de septiembre); cierre formal el 3 de noviembre:** Inicialización de repositorios, configuración de CI/CD (GitHub Actions a Vercel/Render), modelado de la base de datos (PostgreSQL/Supabase), setup del framework base (React 19, Python 3.12 / Django 5, Zustand) y Dockerización del entorno.
* **Sprint 1 - Entrega 5 (Cimientos y Auth) · 21 de octubre – 3 de noviembre:**

  * HUs a desarrollar: HU-06, HU-07, HU-10, HU-01, HU-02.
  * *Objetivo:* El cliente puede registrarse, ver servicios, ver disponibilidad del barbero y crear una reserva en la base de datos.
* **Sprint 2 - Entrega 6 (Gestión Operativa y Core de Innovación) · 4–17 de noviembre:**

  * HUs a desarrollar: HU-08, HU-09, HU-03, HU-04, HU-19.
  * *Objetivo:* Los administradores pueden gestionar horarios, roles y ausencias, y el backend comienza a registrar y calcular el `RiskScore` de inasistencias.
* **Sprint 3 - Entrega 7 (Transacciones y Automatización) · 18 de noviembre – 1 de diciembre:**

  * HUs a desarrollar: HU-05, HU-11, HU-12, HU-14, HU-20.
  * *Objetivo:* Se implementan notificaciones, el módulo de POS (Check-out), el descuento de inventario, el cálculo de la nómina de barberos y el cobro dinámico para clientes riesgosos.
* **Sprint 4 - Entrega 8 (Estabilización, Analítica y Cierre) · 2–15 de diciembre:**

  * HUs a desarrollar: HU-13, HU-15, HU-16, HU-17, HU-18.
  * *Objetivo:* Implementación del Dashboard analítico, cierre de cajas, feedback del cliente, pruebas de integración (Pytest-Django / Vitest), acta de aceptación y despliegue del release v1.0.

---

## SECCIÓN 5: ESTRATEGIA DE HERRAMIENTAS Y DOCUMENTACIÓN

**a) Stack Tecnológico Definitivo:**

* **Frontend:** React 19 + Tailwind CSS v4 + Zustand
* **Backend & IA:** Python 3.12 / Django 5 (Django REST Framework) + `scikit-learn` / `pandas` (*SmartGuard*)
* **Base de Datos & Auth:** PostgreSQL (Supabase) + JWT (`djangorestframework-simplejwt`) + Django ORM
* **Testing & Calidad:** Vitest (Frontend) + Pytest-Django (Backend) + ESLint / Ruff / Black
* **DevOps & Hosting:** Vercel (Frontend) + Render (Backend Django API) + Docker & GitHub Actions

**b) NotebookLM (Motor de Conocimiento y Q&A del Proyecto):**

* **Fuentes a Cargar:** Syllabus y rúbricas de la materia 750031C, actas de requerimientos en PDF, especificaciones técnicas de la arquitectura, y transcripciones de las reuniones de Planning/Retrospectiva.
* **Uso/Prompts Sugeridos:** Utilizar NotebookLM como asistente del Scrum Master con prompts como: *"Basado en los requerimientos de la Entrega 6 y el acta de reunión de ayer, ¿qué criterios de aceptación faltan por definir para el módulo de horarios?"* o *"Resume los riesgos técnicos documentados sobre la integración de la pasarela de pagos"*.

**c) Jira (Tableros Scrum y Flujo de Trabajo):**

* **Estructura:** Tipo de Proyecto: *Scrum de Software*. Crear las 4 Épicas y asociar las 20 Historias de Usuario correspondientes.
* **Flujo de Estados:** `To Do` → `In Progress` (desarrollo activo) → `In Review` (Pull Request abierto en GitHub, code review) → `QA` (Pruebas en entorno staging) → `Done`.
* **Etiquetas/Componentes:** Utilizar etiquetas obligatorias: `frontend`, `backend`, `database`, `innovation`, `bug`.

**d) Notion / Confluence (Bitácora Activa y Documentación Formal):**

* **Carpeta 1 - Planificación e Inicio:** Acta de Constitución (Project Charter), Matriz de Riesgos y Matriz de Stakeholders.
* **Carpeta 2 - Ceremonias Ágiles:** Actas de Sprint Planning, Daily Scrum logs (bloqueos identificados), Sprint Review y minutas de Retrospectivas.
* **Carpeta 3 - Arquitectura y QA:** Diagramas C4 (Contexto y Contenedores), Modelo Entidad-Relación de la base de datos relacional, Diccionario de datos y Reportes de Coevaluación del equipo para las entregas de la universidad.

---

## SECCIÓN 6: ENTORNO LOCAL (GUÍA RÁPIDA)

1. **Requisitos:** Docker Desktop y la [Supabase CLI](https://supabase.com/docs/guides/local-development/cli/getting-started) (`supabase --version`).
2. **Clonar y crear el `.env`:** `cp .env.example .env` (en PowerShell: `Copy-Item .env.example .env`). El `.env` no se sube a git. Si ya tenias un `.env`, cambia las variables `POSTGRES_*` y `SUPABASE_*` por las de `.env.example`.
3. **Levantar la base de datos local (Supabase):** `supabase start` (la primera vez descarga las imagenes, tarda). Luego `supabase status` muestra la **anon key**: pegala en `SUPABASE_ANON_KEY` de tu `.env`. Para apagarla: `supabase stop`.
4. **Editar `.env`:** generar la `DJANGO_SECRET_KEY` (`python -c "from django.core.management.utils import get_random_secret_key as g; print(g())"`). Las credenciales de la base ya son las del Supabase local (`postgres`/`postgres`, puerto 54322).
5. **Levantar los servicios:** `docker compose up -d` (frontend en `http://localhost:5173`, backend en `http://localhost:5000`).
6. **Migrar y crear el superusuario:** `docker compose exec backend python manage.py migrate` y `docker compose exec backend python manage.py createsuperuser`. El panel de Django queda en `http://localhost:5000/admin/`.
7. **Ver la base de datos:** Supabase Studio en `http://127.0.0.1:54323`, o pgAdmin/DBeaver con host `localhost`, puerto **54322**, usuario `postgres`, contraseña `postgres`, base `postgres`.
8. **Nunca desarrolles contra la nube:** las llaves de Supabase Cloud (Staging) no van en el `.env`; solo se configuran en Vercel/Render.

### Correo transaccional (SCRUM-64)

Configura el host, el puerto, el usuario SMTP, la contraseña y un remitente
verificado en el entorno del backend. Los nombres de las variables están en
`.env.example`. Usa `EMAIL_USE_TLS=True` para STARTTLS o `EMAIL_USE_SSL=True`
para TLS implícito, según el puerto de tu proveedor. Activa una sola opción.
En Render Free, selecciona un proveedor con un puerto alternativo como 2525,
ya que Render bloquea 25, 465 y 587 en ese plan.

Aplica la migración con `docker compose exec backend python manage.py migrate`
en local o con `python manage.py migrate` en el entorno del backend desplegado.
Para enviar un aviso desde el backend:

```python
from apps.notificaciones.services import send_notification_email

delivery = send_notification_email(
    recipient="cliente@example.com",
    subject="Recordatorio de tu cita",
    body="Tu cita es mañana a las 10:00.",
)
```

Cada llamada crea un registro. `sent` indica que el backend de correo aceptó
el envío, `failed` registra el tipo de error y `pending` indica un intento
aún sin resultado registrado. Si el aviso depende de una operación con
`transaction.atomic()`, programa la llamada con `transaction.on_commit()`.

### Recordatorios de citas (HU-05 / SCRUM-63)

El comando `python manage.py enviar_recordatorios` envía el aviso de 24 h y el de
2 h de las citas pendientes o confirmadas, usando el correo de arriba. Es
idempotente: cada cita recibe como máximo un aviso de cada tipo por más veces que
se ejecute, así que se puede programar con frecuencia. Si no hay `EMAIL_HOST`, los
correos se imprimen en la consola en vez de enviarse.

El comando no se programa solo: necesita un cron que lo ejecute cada 10 minutos.
Por ahora el proyecto solo corre en local, así que se usa la opción local de abajo.

- **Staging / producción (Render):** aún no hay despliegue; cuando exista, crea un **Cron Job** con el mismo repositorio,
  rama y variables de entorno que el servicio del backend (incluida la base de
  datos y el SMTP), comando de build igual al del backend, comando
  `python manage.py enviar_recordatorios` y programación `*/10 * * * *`. El job
  termina con error solo si hubo fallos de base de datos, y Render lo muestra.
- **Local:** una vez, `docker compose exec backend python manage.py enviar_recordatorios`.
  Para que se repita cada 10 minutos mientras pruebas:
  `docker compose --profile recordatorios up -d recordatorios` (y
  `docker compose --profile recordatorios stop recordatorios` para apagarlo).

La cita debe quedar en la ventana: el aviso de 24 h sale cuando faltan más de
23 h 30 min y hasta 24 h; el de 2 h, cuando faltan más de 1 h 30 min y hasta 2 h.
Una cita reservada cuando su ventana ya pasó no recibe ese aviso.

## Matriz de acceso por rol (HU-09 / SCRUM-67)

| Ruta y acción de API | Sin sesión | Cliente | Barbero | Administrador |
| --- | --- | --- | --- | --- |
| `GET /api/v1/services`, `GET /api/v1/services/{id}` | Servicios activos | Servicios activos | Servicios activos | Servicios activos e inactivos |
| `POST /api/v1/services`, `PUT /api/v1/services/{id}`, `DELETE /api/v1/services/{id}` | 401 | 403 | 403 | Permitido |
| `GET /api/v1/availability` | Público | Permitido según contexto | Permitido con membresía | Permitido con membresía |
| `POST /api/v1/appointments` | Público, requiere datos de contacto | Permitido según contexto | Permitido con membresía | Permitido con membresía |
| `GET /api/v1/appointments/mine` | 401 | 403 | Citas pendientes propias en su barbería (con `?include_overdue=1`, también las confirmadas sin completar de días anteriores) | 403 |
| `POST /api/v1/appointments/{id}/complete` | 401 | 403 | Cita propia confirmada que ya inició | 403 |
| `POST /api/v1/appointments/{id}/no-show` | 401 | 403 | Cita propia confirmada que ya inició: queda como inasistencia | 403 |
| `GET` y `POST /api/v1/barbers/me/portfolio` | 401 | 403 | Portafolio propio, con barbero activo vinculado | 403 |
| `GET /api/v1/barbers/candidates` y `POST /api/v1/barbers` | 401 | 403 | 403 | Admin de la barbería: lista usuarios con rol barbero sin ficha y los da de alta |
| `PATCH /api/v1/barbers/{id}/commission` | 401 | 403 | 403 | Barbero de su barbería activa |
| `GET /api/v1/payroll` | 401 | 403 | 403 | Nómina de su barbería activa |
| `GET /api/v1/payroll/{barbero_id}/commissions` | 401 | 403 | 403 | Comisiones de un barbero de su barbería activa |
| `GET /api/v1/barbers/me/balance` | 401 | 403 | Saldo y comisiones propios | 403 |
| `GET /api/v1/auth/protected-test` | 401 | 403 | 403 | Permitido |
| `GET /api/v1/scores/me` | 401 | Puntaje e historial propios | 403 | 403 |
| `GET /api/v1/scores/clients` | 401 | 403 | 403 | Clientes de la barbería de su membresía activa |
| `POST /api/v1/appointments/{id}/rating` | 401 | Califica su propia cita completada o pagada, una sola vez (cita ajena: 404) | 403 | 403 |
| `GET /api/v1/barbers/me/score` | 401 | 403 | Su propia reputación, con barbero activo vinculado | 403 |
| `GET /api/v1/scores/barbers` | 401 | 403 | 403 | Reputación de los barberos activos de su barbería |
| `POST /api/v1/deposits/webhook` | Token de la pasarela | Token de la pasarela | Token de la pasarela | Token de la pasarela |
| `POST /api/v1/deposits/{referencia}/register` | 401 | 403 | 403 | Registra el abono de un pago manual en su barbería |
| Finanzas (`/admin/finanzas` en el criterio de la HU), POS y asignación de roles, al incorporar sus APIs | 401 | 403 | 403 | Permitido |

Importa `SoloAdministrador` o `SoloBarbero` desde `apps.usuarios.permissions`
y decláralo en `permission_classes` de la vista. Cuando una acción admita
varios roles, usa `HasRole` con los valores de `Rol`. La autenticación JWT de
HU-06 devuelve 401 cuando falta un token válido en una ruta protegida. El
permiso consulta el rol vigente en el perfil y devuelve 403 a un usuario
autenticado con un rol distinto del requerido. Las rutas de agenda mantienen
su acceso público y resuelven el contexto de barbería por separado.

En `develop`, el catálogo usa `is_staff` para decidir quién puede modificar
servicios y ver los inactivos. SCRUM-68 aplica la política de catálogo de esta
matriz. Las APIs de finanzas, POS y asignación de roles están pendientes de
incorporar. El 403 para un barbero en una ruta exclusiva de administrador se
verifica con JWT en `GET /api/v1/auth/protected-test`.


## Período de nómina (HU-12)

`GET /api/v1/payroll` y `GET /api/v1/payroll/{barbero_id}/commissions` aceptan
`from` y `to` opcionales en formato `YYYY-MM-DD`. Las fechas se aplican a
la fecha del pago en la zona horaria de la barbería e incluyen ambos días
límite. El rango restringe `period_total`, `services_count` y el detalle
administrativo. `pending_balance` suma todas las comisiones pendientes del
barbero. El detalle usa el porcentaje registrado al cobrar.
