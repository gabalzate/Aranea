# Metabase OSS para ARANEA

Metabase Open Source se autoaloja en la composición de ARANEA y consulta
PostgreSQL mediante un rol exclusivo de lectura. La conexión termina en las
vistas agregadas del esquema `analytics`; no utiliza las tablas del expediente
privado en `public`.

La validación contra el servicio Metabase se realiza en el servidor. Esta guía
deja reproducibles la migración, los permisos, la conexión y las comprobaciones.

## 1. Límite de datos y permisos

El nombre real del rol es el valor de `METABASE_READER_USER` (por defecto,
`aranea_metabase_ro`). Es el equivalente operativo del rol `metabase_reader`:
tiene `LOGIN`, límite de diez conexiones, transacciones de solo lectura y un
`statement_timeout` de 30 segundos. Sus credenciales son independientes de las
de Django, del propietario de la base de Metabase y del superusuario inicial.

El rol recibe únicamente:

- `CONNECT` a la base ARANEA;
- `USAGE` sobre el esquema `analytics`;
- `SELECT` sobre las seis vistas enumeradas abajo.

`roles.sql` revoca explícitamente sus permisos sobre `public`, sus tablas,
secuencias y funciones, y también retira privilegios futuros que el script de
inicialización pudiera haber concedido. No se debe sustituir esta configuración
por `GRANT SELECT ON ALL TABLES IN SCHEMA public`.

| Vista | Contenido agregado |
| --- | --- |
| `analytics.embudo` | Cohortes semanales completas de 30 días: empresas, primer borrador, primer diagnóstico y tasas. |
| `analytics.tiempos_cola` | Medianas hasta publicación y primera decisión, solicitudes abiertas y antigüedad de la cola. |
| `analytics.tasa_correccion` | Informes devueltos o corregidos y tasas científica/editorial, sin exponer motivos. |
| `analytics.costo_por_diagnostico` | Costo COP de intentos y minutos de revisión por diagnóstico aprobado, con cobertura de datos. |
| `analytics.reuso_acervo` | Series `operaciones`, `compuestos` y `referencias`; acervo, nuevo, mixto, pendientes y tasa de reuso. |
| `analytics.uso_posterior` | Conteos y fechas de las primeras vistas, decisiones y descargas registradas. |

Las vistas excluyen `evaluacion` y `demo`, devuelven `NULL` cuando una tasa o un
costo unitario tiene denominador cero y suprimen los desgloses con menos de tres
empresas. Solo contienen conteos, tasas, fechas y categorías cerradas: no nombres,
fórmulas, pasajes, motivos, textos de modelos ni identidad de revisores. La vista
de costo suma solamente importes registrados en COP; no hace conversiones de
moneda. La de uso posterior resume los hitos disponibles y no inventa
denominadores que los registros todavía no relacionan.

## 2. Aplicar migraciones y privilegios

Configure primero las variables descritas en
[`deploy/README.md`](../README.md), incluidas `METABASE_READER_USER`,
`METABASE_READER_PASSWORD`, `MB_ENCRYPTION_SECRET_KEY` y el acceso adicional de
Caddy. Desde la raíz del repositorio en el servidor:

```sh
# Validar la composición sin imprimir los secretos interpolados.
docker compose config --quiet

# Inicializar PostgreSQL y aplicar las seis vistas de analytics.
docker compose up -d db
docker compose run --rm web python manage.py migrate

# Crear o actualizar el rol y restringirlo a las seis vistas.
# Este paso es obligatorio también en un volumen recién inicializado.
docker compose exec -T db sh -c '
  exec psql --set=ON_ERROR_STOP=1 \
    --username "$POSTGRES_USER" \
    --dbname "$POSTGRES_DB" \
    --set=app_database="$POSTGRES_DB" \
    --set=app_user="$ARANEA_APP_USER" \
    --set=reader_user="$METABASE_READER_USER" \
    --set=reader_password="$METABASE_READER_PASSWORD"
' < deploy/metabase/roles.sql

# Iniciar la aplicación, Metabase y el único acceso HTTP público.
docker compose up -d
docker compose ps
```

`roles.sql` es idempotente. Si el rol ya existe, conserva el nombre, rota su
contraseña al valor configurado y vuelve a aplicar todas las revocaciones y
concesiones. Debe ejecutarse después de restaurar una copia con otro propietario
y después de una migración que cambie el conjunto aprobado de vistas. El script
de inicialización de PostgreSQL solo corre con un volumen vacío; nunca sustituye
este paso en un volumen existente.

## 3. Abrir Metabase y crear la conexión

1. Abra `https://METABASE_DOMAIN`, sustituyendo el dominio configurado. Caddy
   pedirá primero el usuario y la contraseña adicionales de
   `METABASE_BASIC_AUTH_USER`; después, cree la cuenta administradora propia de
   Metabase. Ninguno de estos accesos reemplaza al otro.
2. En **Admin → Databases → Add database**, elija **PostgreSQL** y complete:

   | Campo | Valor |
   | --- | --- |
   | Host | `db` |
   | Puerto | `5432` |
   | Base de datos | `ARANEA_DB_NAME` (por defecto, `aranea`) |
   | Usuario | `METABASE_READER_USER` |
   | Contraseña | `METABASE_READER_PASSWORD` |
   | Esquemas visibles | únicamente `analytics` |

   La base `metabase` es exclusivamente el almacén interno de Metabase. No la
   seleccione para los indicadores. No use el rol de Django, el propietario de
   esa base ni el superusuario de PostgreSQL.
3. Guarde y ejecute la sincronización del esquema. Solo deben aparecer las seis
   vistas anteriores. No publique PostgreSQL `5432` ni Metabase `3000` fuera de
   la red interna de Compose; el acceso web público es Caddy.

## 4. Construir los seis indicadores

Cree una colección interna llamada **Telemetría ARANEA** y una pregunta por
vista. Cada pregunta debe partir de la vista, no de SQL contra tablas `public`.

1. **Embudo de alta a diagnóstico.** Use `embudo`; muestre `cohorte` en el eje
   temporal y las tasas de borrador y diagnóstico como líneas. Añada tarjetas o
   tooltips con `empresas`, `con_borrador` y `con_diagnostico_30_dias` para no
   interpretar una tasa sin su base. Solo hay cohortes con observación completa.
2. **Espera y cola.** Use `tiempos_cola` para tarjetas con las dos medianas, las
   solicitudes abiertas y su antigüedad mediana/máxima. La espera de revisión es
   una aproximación desde la solicitud porque el registro actual no conserva la
   fecha real de entrada a la cola.
3. **Corrección y devolución.** Use `tasa_correccion`; presente las tasas de
   devolución, científica y editorial junto a los conteos de informes. Los
   motivos privados se clasifican dentro de PostgreSQL y no llegan a Metabase.
4. **Costo por diagnóstico aprobado.** Use `costo_por_diagnostico`; muestre
   `costo_unitario` en COP junto a `costo_total`, solicitudes cerradas,
   diagnósticos aprobados, proporción estimada e importes faltantes. El numerador
   incluye el trabajo cerrado sin aprobación y los minutos se valoran a
   90.000 COP/hora.
5. **Reuso del acervo.** Use `reuso_acervo`; filtre o agrupe por `serie`, grafique
   `tasa_reuso` y muestre `acervo`, `nuevo`, `mixto` y `pendientes`. Los pendientes
   nunca entran en el denominador.
6. **Uso posterior.** Use `uso_posterior`; cree una tabla por `tipo` con `hitos`,
   `empresas`, `primer_hito` y `ultimo_hito` para revisar las primeras vistas,
   decisiones y descargas efectivamente registradas.

Conserve en cada panel los conteos de base y la cobertura. La revisión mensual
corresponde a quien administra DatosCol. La medición operativa se conserva 12
meses, igual que el expediente; los agregados de producto no tienen límite, según
`docs/telemetria.md` §3.

## 5. Comprobar que el rol no lee una tabla privada

Esta comprobación usa el usuario administrador dentro del contenedor y cambia al
rol efectivo con `SET ROLE`; no imprime su contraseña. Desde la raíz:

```sh
docker compose exec -T db sh -c '
  exec psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    --set=reader_user="$METABASE_READER_USER"
' <<'SQL'
SET ROLE :"reader_user";
SELECT COUNT(*) FROM analytics.costo_por_diagnostico;
SELECT has_table_privilege(
    :'reader_user', 'public.cuentas_empresa', 'SELECT'
) AS puede_leer_empresas;
SELECT id, nombre FROM public.cuentas_empresa LIMIT 1;
RESET ROLE;
SQL
```

La primera consulta debe devolver un conteo. `puede_leer_empresas` debe ser `f` y
la última consulta debe fallar con `permission denied for schema public` (o para
la tabla). Ese error es la prueba esperada, no un fallo de despliegue. Repita la
prueba después de restaurar o cambiar roles. No acepte la conexión si devuelve
cualquier fila de `cuentas_empresa`.

## 6. Licencia y operación

Metabase OSS se distribuye bajo **AGPLv3**. Autoalojarlo no añade una tarifa de
licencia de Metabase, pero sí exige revisar y cumplir las obligaciones de la
licencia, especialmente si se modifica y se ofrece el servicio por red. Consulte
la [licencia oficial de Metabase](https://www.metabase.com/license) y el texto
AGPLv3 antes de distribuir modificaciones.

Antes de aceptar datos reales, fije una versión o digest inmutable de la imagen,
pruebe sus actualizaciones, restaure una copia de la base de metadatos y repita la
verificación de privilegios. No incluya capturas ni exportaciones con datos
privados en tableros públicos.
