-- Ejecutar en el SQL Editor del proyecto de Supabase EN LA NUBE, despues del
-- primer despliegue del backend (cuando las tablas ya existen).
--
-- Por que: la llave publica (anon) viaja en el frontend y Supabase le da acceso
-- por defecto a las tablas de `public`. Sin esto, cualquiera podria leer
-- usuarios, citas o pagos saltandose la API de Django. Django no se ve afectado:
-- se conecta como el dueno de las tablas.

BEGIN;

REVOKE ALL ON ALL TABLES IN SCHEMA public FROM anon, authenticated;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM anon, authenticated;

-- Para las tablas que creen las migraciones futuras.
ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM anon, authenticated;
ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM anon, authenticated;

-- Unica excepcion: Realtime necesita leer estas columnas para refrescar las
-- franjas libres (SCRUM-54). No incluyen datos del cliente ni precios.
GRANT SELECT (id, barber_id, start_at, end_at, status) ON public.citas_cita TO anon;

COMMIT;

-- Comprobacion: debe devolver false, false, true.
SELECT
  has_table_privilege('anon', 'public.auth_user', 'SELECT') AS lee_usuarios,
  has_column_privilege('anon', 'public.citas_cita', 'contact_phone', 'SELECT') AS lee_telefonos,
  has_column_privilege('anon', 'public.citas_cita', 'start_at', 'SELECT') AS lee_horarios;
