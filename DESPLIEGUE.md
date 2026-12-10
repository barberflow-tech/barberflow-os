# Despliegue de BarberFlow (Supabase + Render + Vercel)

Todo con planes gratuitos. Las claves se escriben solo en los paneles de cada
servicio: nunca en el repositorio ni en tu `.env` local.

Antes de empezar, estos archivos deben estar fusionados en `develop`:
`render.yaml`, `frontend/vercel.json` y `supabase/produccion_seguridad.sql`.

## 1. Supabase (base de datos y fotos)

1. Crea un proyecto en <https://supabase.com>, región **East US (North Virginia)**.
   Guarda la contraseña de la base de datos.
2. En **Connect → Session pooler** anota el host (`aws-...pooler.supabase.com`) y
   el usuario (`postgres.<id-del-proyecto>`).
3. En **Storage** crea un bucket **público** llamado `barber-portfolios`.
4. En **Project Settings → API Keys** ubica la URL del proyecto, la llave
   pública (anon / publishable) y la llave secreta.

## 2. Render (backend)

1. En <https://render.com>: **New → Blueprint** y elige el repositorio, rama `develop`.
2. Render lee `render.yaml` y pide estas variables:

| Variable | Valor |
| --- | --- |
| `POSTGRES_HOST` | host del Session pooler |
| `POSTGRES_USER` | `postgres.<id-del-proyecto>` |
| `POSTGRES_PASSWORD` | contraseña de la base |
| `SUPABASE_URL` | `https://<id-del-proyecto>.supabase.co` |
| `SUPABASE_SECRET_KEY` | llave secreta de Supabase |
| `CORS_ALLOWED_ORIGINS` | URL de Vercel (paso 4) |
| `FRONTEND_URL` | URL de Vercel (paso 4) |

   Como la URL de Vercel aún no existe, pon `https://pendiente.vercel.app` y
   cámbiala en el paso 4.
3. Al terminar, abre `https://<tu-servicio>.onrender.com/api/v1/services`: debe
   responder una lista (vacía al principio).

## 3. Seguridad de la base (obligatorio)

En Supabase, **SQL Editor**: pega y ejecuta `supabase/produccion_seguridad.sql`.
El resultado debe ser `false, false, true`.

## 4. Vercel (frontend)

1. En <https://vercel.com>: **Add New → Project**, elige el repositorio.
2. **Root Directory:** `frontend`.
3. Variables de entorno:

| Variable | Valor |
| --- | --- |
| `VITE_API_URL` | `https://<tu-servicio>.onrender.com` (sin barra final) |
| `VITE_SUPABASE_URL` | `https://<id-del-proyecto>.supabase.co` |
| `VITE_SUPABASE_ANON_KEY` | llave **pública** (nunca la secreta) |

4. Despliega. En **Settings → Git**, deja `develop` como rama de producción.
5. Copia la URL final y ponla en Render en `CORS_ALLOWED_ORIGINS` y `FRONTEND_URL`.

## 5. Datos de demostración

El plan gratuito de Render no tiene consola, así que se cargan desde tu equipo.
Este comando crea la barbería, los servicios, los barberos y tres usuarios
(`admin@`, `barbero@` y `cliente@barberflow.test`). Usa una contraseña propia:
la de por defecto está publicada en el repositorio.

```bash
docker compose build backend
docker compose run --rm \
  -e POSTGRES_HOST=<host-del-pooler> \
  -e POSTGRES_PORT=5432 \
  -e POSTGRES_USER=postgres.<id-del-proyecto> \
  -e POSTGRES_PASSWORD='<contraseña-de-la-base>' \
  -e POSTGRES_DB=postgres \
  -e PGSSLMODE=require \
  -e DJANGO_DEBUG=True \
  backend python manage.py seed_demo --password '<contraseña-nueva>'
```

## 6. Verificación

- [ ] La portada carga y recargar `/login` no da 404.
- [ ] Iniciar sesión como administrador y recargar la página mantiene la sesión.
- [ ] Crear una reserva como visitante.
- [ ] Subir una foto al portafolio como barbero.
- [ ] Con dos pestañas abiertas, cancelar una cita libera la franja en la otra.

## Limitaciones del plan gratuito

- El backend se duerme tras unos 15 minutos sin uso y la primera petición tarda
  cerca de un minuto. **Ábrelo antes de una demostración.**
- Safari (iPhone) y los navegadores que bloquean cookies de terceros pueden
  cerrar la sesión al recargar, porque frontend y backend están en dominios
  distintos.
- Los correos no se envían: quedan en los logs de Render.
- Los recordatorios y el vencimiento de abonos necesitan un Cron Job, que en
  Render es de pago. La reserva ya libera por sí sola las franjas vencidas.
