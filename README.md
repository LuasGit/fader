# Workflow de alquiler de equipos de sonido

Sistema de gestión de trámites para una empresa de sonido. Un cliente puede solicitar un alquiler o reservar equipos para un evento. El encargado, el técnico, caja y el administrador intervienen en distintas etapas del mismo ticket. Cada participante ve qué debe atender, quién recibió el trámite después y cómo terminó.

**Estado del proyecto.** FastAPI ejecuta los cuatro flujos protegidos con sesiones por rol, tickets, bandejas e historial. El panel de Next.js incluye atención de tareas, inventario, editor de flujos lineales y actualización en vivo de las bandejas.

## Pantallas y seguimiento de un trámite

Cada proceso guarda una clave `pantalla` y un `modo_pantalla` obligatorio en PostgreSQL. Los modos son `inicio`, `fin`, `confirmacion` y `formulario`. Una confirmación tiene una pantalla identificable y se atiende enviando `{}`. Los formularios existentes conservan sus claves. La migración `0010_pantallas` completa las claves faltantes sin cambiar las versiones de los tickets ni sus transiciones.

En el detalle del ticket, cualquier participante con acceso puede ver el paso anterior, el historial y los siguientes pasos con su rol responsable. Cuando hay una decisión, el detalle distingue las ramas. La próxima intervención para el rol de la sesión indica qué pasos podrían corresponderle según el recorrido.

## Arranque local

Con Docker Desktop abierto, desde la raíz del proyecto en PowerShell:

```powershell
Copy-Item .env.example .env
docker compose up --build -d
docker compose exec api python -m app.create_user mariana.arias encargado
```

El último comando solicita la clave de forma interactiva. Se puede repetir con otra cuenta y cualquiera de los roles `cliente`, `encargado`, `tecnico`, `caja` o `administrador`. La clave debe tener al menos 12 caracteres.

- [Panel Fader](http://localhost:3000)
- [Estado de PostgreSQL y Redis](http://localhost:8000/health)
- [Documentación interactiva de la API](http://localhost:8000/docs)

En el panel usa la misma cuenta que en Swagger. En **Nuevo trámite**, elige uno de los flujos de tu rol. La **Bandeja de entrada** muestra las tareas pendientes y la **Bandeja de salida** conserva el acceso al detalle de tus atenciones. **En vivo** indica que el panel recibe avisos de cambios. Si se interrumpe la conexión, el panel consulta periódicamente la API y conserva el botón **Actualizar**.

La campana muestra los avisos de tareas pendientes para tu rol o tu cuenta. Al abrir un aviso desde la campana se marca como leído y se abre el trámite. **Marcar todos como leídos** actualiza únicamente tu cuenta. El estado de lectura se conserva entre sesiones y el aviso sale de la lista cuando se atiende la tarea.

Los roles internos pueden consultar y buscar equipos en **Inventario**. El administrador puede registrar equipos y usar **Administración de flujos** para consultar recorridos protegidos y publicar, reordenar, versionar o retirar flujos lineales. El proxy local de Next.js conserva la cookie de sesión de FastAPI y el navegador usa el mismo origen para el panel y sus solicitudes.

### Gestión de usuarios

En el menú **Usuarios**, el administrador puede crear cuentas, buscar por usuario o rol, editar el rol y cambiar la contraseña. Las contraseñas tienen entre 12 y 256 caracteres. Al editar una cuenta, deja la nueva contraseña vacía si quieres conservar la actual.

Desactivar una cuenta bloquea su acceso y conserva sus referencias en tickets y auditoría. Para reactivarla, vuelve a marcar **Cuenta activa**. Los cambios de nombre de usuario, rol, contraseña o estado cierran las sesiones existentes. Las altas, ediciones y desactivaciones se registran en **Auditoría**.

### Auditoría

El administrador puede abrir **Auditoría** desde el menú lateral. **Trámites** muestra los pasos pendientes y atendidos, con el usuario que inició el ticket, el actor que atendió el paso, el rol, el flujo y su versión, las fechas, la respuesta y el destino. Selecciona un número de ticket para aislar su recorrido. Los filtros de fecha de esta vista se aplican a la entrada del paso y usan los días de Bolivia.

**Cambios administrativos** registra las altas de equipos y la publicación, versionado, archivo y eliminación de flujos. Cada cambio se guarda en la misma transacción que la operación. Los pasos históricos se consultan a partir de las tareas existentes. La bitácora administrativa empieza con la migración `0009_auditoria`.

La API ofrece `GET /admin/auditoria/tareas` y `GET /admin/auditoria/cambios`, con filtros y paginación. Las dos vistas requieren el rol administrador y exponen metadatos de seguimiento.

Desde la documentación interactiva, envía `usuario` y `clave` a `POST /auth/login` y consulta `GET /auth/me` para comprobar el rol de la sesión. Para finalizarla, usa `POST /auth/logout` con el encabezado `X-Workflow-Request: logout`.

Compose aplica la migración antes de iniciar la API. Usa `docker compose down` para detener los servicios y conservar los datos. La configuración de ejemplo usa HTTP local. Para un entorno con HTTPS, configura credenciales propias y activa `SESSION_COOKIE_SECURE`.

### Cargar datos iniciales

En el entorno local, puedes cargar cuentas, inventario y tickets con un solo comando. Elige una clave inicial de al menos 12 caracteres cuando la terminal la solicite.

```powershell
docker compose exec api python -m app.seed
```

La carga es opcional y se aplica una sola vez por base de datos. Incluye ocho cuentas con nombres ficticios, diez equipos y expedientes de los cuatro flujos. Si detecta un usuario o código de equipo que ya existe, cancela la operación y conserva los registros existentes.

| Cuenta | Qué puedes revisar en el panel |
| --- | --- |
| `lucia.vargas` | F4. Completar los documentos solicitados. |
| `valeria.quispe` | Encargada. Revisar las solicitudes que pasen a su bandeja. |
| `paola.flores` | Caja. Registrar el anticipo de la presentación del Centro Cultural Sopocachi. El 50 % es Bs 925 (`92500` centavos). |
| `diego.mamani` | Técnico. Preparar el subwoofer del alquiler de Mateo Mercado. |
| `andres.rojas` | Administrador. Aprobar o rechazar el presupuesto del amplificador en mantenimiento. |
| `sofia.aguilar` | Cliente. Consultar en la bandeja de salida un alquiler cerrado con devolución de garantía. |

Las reservas y alquileres pendientes usan fechas relativas al día de la carga. La reserva pendiente respeta la retención de 24 horas. Para generar claves independientes, usa `docker compose exec api python -m app.seed --archivo-acceso /tmp/fader-acceso.local.txt` y copia el archivo con `docker compose cp api:/tmp/fader-acceso.local.txt ./fader-acceso.local.txt`. Ese archivo está excluido del repositorio.

### Probar el registro de cliente en Swagger

Actualiza el entorno con `docker compose up --build -d` y crea cuentas de los roles `cliente`, `encargado` y `administrador` mediante el comando anterior. En Swagger, deja vacío el campo `workflow_session`. El navegador envía la cookie de la sesión activa. Para alternar roles, inicia sesión con la cuenta correspondiente o usa perfiles separados del navegador.

1. Como cliente, ejecuta `POST /flujos/registro_cliente/tickets` con el encabezado `X-Workflow-Request` igual a `workflow`. Guarda el `ticket_id`. La primera tarea es `p1`.
2. Usa `GET /bandejas/entrada` para encontrar el ID de la tarea pendiente. Ejecuta `POST /tareas/{tarea_id}/atender` con el mismo encabezado. Para `p1`, envía `{"nombre":"Mariana Arias","ci":"LP-8293147","referencia_documental":"Expediente RC-132"}`.
3. Entra como encargado, consulta el expediente con `GET /tickets/{ticket_id}` y atiende `p2` enviando `{}`. En `p3`, envía `{"respuesta":false}` para devolverlo al cliente. El cliente atiende `p4` con `{"referencia_documental":"Expediente corregido"}`. La revisión reaparece como una tarea nueva `p2` en el mismo ticket.
4. Con documentos completos, marca `true` en `p3`. Atiende `p5` con `{}` e indica en `p6` si figura como moroso. Si marcas `true`, un administrador atiende `p7` con `{}` y decide en `p8` enviando `{"respuesta":true}` para autorizar con garantía extra o `{"respuesta":false}` para rechazar.
5. Cuando se autoriza el registro, el encargado atiende `p9` y `p10` enviando `{}` en cada tarea. El cliente ve su código en el detalle del ticket y confirma la recepción atendiendo `p11` con `{}`. `GET /bandejas/salida` muestra las tareas completadas por la cuenta activa.

Esta entrega registra una referencia documental de texto y acepta las verificaciones del encargado como respuestas explícitas. La carga de archivos y la consulta automática de morosidad quedan para una integración posterior.

### Probar mantenimiento en Swagger

1. Como administrador, registra un equipo con `POST /equipos` y el cuerpo `{"codigo":"AMP-01","nombre":"Amplificador"}`. Guarda el `id`. `GET /equipos` muestra el inventario a los roles internos.
2. Como encargado, inicia `POST /flujos/mantenimiento_equipo/tickets` con `{"equipo_id":1}`, usando el ID del equipo. El equipo pasa a `mantenimiento` al abrir el ticket y el encargado recibe `p1`.
3. Para cada paso, busca el ID de tarea actual en `GET /bandejas/entrada` y envía sus datos con `POST /tareas/{tarea_id}/atender`. En los tres endpoints POST del recorrido, usa `X-Workflow-Request: workflow`.

| Rol | Paso | Cuerpo de ejemplo |
| --- | --- | --- |
| Encargado | p1 · Registrar falla | `{"falla":"No emite sonido"}` |
| Técnico | p2 · Diagnosticar | `{"diagnostico":"Daño en etapa de salida"}` |
| Técnico | p3 · Decidir si es reparable | `{"respuesta":true}` |
| Técnico | p4 · Cotizar | `{"repuestos_centavos":2500,"mano_obra_centavos":500}` |
| Administrador | p5 · Aprobar el gasto | `{"respuesta":true}` |
| Técnico | p6 · Registrar reparación | `{"reparacion":"Etapa de salida reparada"}` |
| Técnico | p7 · Registrar prueba | `{"prueba":"Se comprobó la salida de audio"}` |
| Técnico | p8 · Decidir si pasó la prueba | `{"respuesta":true}` |
| Encargado | p9 · Reingresar al inventario | `{}` |
| Administrador | p11 · Autorizar baja | `{"motivo_baja":"Falla irreparable"}` |
| Administrador | p12 · Registrar baja | `{}` |

Si la prueba falla en `p8`, la tarea vuelve a `p6`. Si la reparación es inviable en `p3` o se rechaza el gasto en `p5`, el administrador recibe `p11`. El equipo vuelve a `disponible` después de `p9` o pasa a `baja` después de `p12`. El detalle del ticket conserva cada intento y su resultado.

### Probar una reserva en Swagger

Como cliente, consulta los identificadores en `GET /equipos/catalogo` e inicia `POST /flujos/reserva_evento/tickets` con `X-Workflow-Request: workflow` y un cuerpo como `{"evento":"Concierto","equipos":[1],"desde":"2030-07-10","hasta":"2030-07-12"}`. Usa IDs existentes y fechas vigentes. El día de inicio está incluido y el día de fin es el primero que queda libre. Se necesitan cuentas de Cliente, Encargado y Caja.

| Rol | Paso | Cuerpo de ejemplo al atender |
| --- | --- | --- |
| Encargado | p1, p2 · Revisar y comprobar disponibilidad | `{}` en cada paso. La API calcula la disponibilidad en p2. |
| Cliente | p3 · Proponer otras fechas si hay conflicto | `{"desde":"2030-07-12","hasta":"2030-07-14"}` |
| Encargado | p4 · Enviar cotización | `{"total_centavos":20000,"detalle":"Mezcladora para el evento"}` |
| Cliente | p5 · Responder a la cotización | `{"respuesta":true}` o `{"respuesta":false}` |
| Encargado | p6 · Procesar la respuesta | `{}`. La API usa la respuesta del cliente. |
| Caja | p8 · Registrar anticipo | `{"monto_centavos":10000,"referencia":"DEP-01"}`; si no hubo pago, `{"monto_centavos":0}`. |
| Caja | p9 · Verificar el anticipo | `{"respuesta":true}` cuando coinciden el importe y la referencia, o `{"respuesta":false}` para anular. |
| Caja | p12 · Emitir recibo | `{}` |
| Encargado | p13 · Confirmar, o p10 · Anular | `{}` |
| Cliente | p14 · Acusar recibo de la confirmación | `{}` |

Las cotizaciones aceptadas retienen los equipos durante 24 horas. Una retención vencida deja de bloquear fechas y Caja puede continuar por la ruta de anulación. Al validar el pago, el bloqueo se mantiene hasta la confirmación y luego cubre las fechas acordadas. Los importes se expresan en centavos y el anticipo se redondea al centavo superior cuando corresponde. Caja registra manualmente el pago y la referencia. El recibo interno se consulta en `GET /tickets/{ticket_id}`.

El inventario permite reportar una falla incluso si existe una reserva confirmada. La reserva conserva sus fechas y requiere coordinación del encargado si el equipo queda fuera de servicio.

### Probar un alquiler en Swagger

Como cliente, completa primero el registro F4 y copia el ID de un equipo de `GET /equipos/catalogo`. Inicia `POST /flujos/alquiler_equipos/tickets` con `X-Workflow-Request: workflow`. Usa `{"equipo_id":1,"desde":"2030-07-10","hasta":"2030-07-12"}` con el ID y las fechas del caso. Esta versión trabaja con un equipo por alquiler. La fecha de fin es el primer día libre.

Busca el ID de cada tarea en `GET /bandejas/entrada`. Envía el cuerpo indicado a `POST /tareas/{tarea_id}/atender` con el mismo encabezado.

| Rol | Pasos | Cuerpo de ejemplo |
| --- | --- | --- |
| Encargado | p1, p2, p4 y p5 | `{}`. La API comprueba el registro, la deuda y la disponibilidad. Si hay disponibilidad, aparta el equipo por las fechas solicitadas. |
| Cliente | p6 · Cambiar equipo o fechas | `{"equipo_id":2,"desde":"2030-07-12","hasta":"2030-07-14"}` |
| Encargado | p7 · Registrar contrato y cotización | `{"alquiler_centavos":10000,"garantia_centavos":4000,"referencia_contrato":"CON-01"}` |
| Cliente | p8 · Registrar su firma | `{"referencia_firma":"FIRMA-01"}` |
| Caja | p9 y p10 · Registrar y validar el pago | `{"monto_centavos":14000,"referencia":"PAGO-01"}` y luego `{"respuesta":true}`. Una respuesta negativa lleva a otro intento de cobro. |
| Caja y Técnico | p11 · Emitir recibo / p12 · Preparar | `{}` en cada paso, con Caja y Técnico respectivamente. |
| Técnico | p13 y p14 · Revisar y corregir | `{"respuesta":true}` para continuar o `{"respuesta":false}` para ir a p14. En p14 envía `{"trabajo_realizado":"Limpieza de conectores"}`. |
| Encargado, Cliente y Técnico | p15, p16, p17 y p18 · Entrega y devolución | `{}` en cada paso. |
| Técnico | p19 y p20 · Evaluar daños | `{"respuesta":true}` si está sin daños. Si es falso, p20 recibe `{"dano_centavos":5000,"detalle":"Gabinete roto"}`. |
| Caja | p21 y p22 · Liquidar y cobrar el saldo | `{"penalidad_centavos":0}`. En p22 envía `{"monto_centavos":1000,"referencia":"SALDO-01"}` si se cobra ese saldo o `{"monto_centavos":0}` si no hubo cobro o si el saldo es cero. |
| Caja y Administrador | p24 · Devolver garantía / p23 · Registrar deuda / p25 · Cerrar | `{}` en el paso que corresponda. El Administrador siempre realiza p25. |

La liquidación aplica la garantía primero a daños y penalidades. Si sobra un importe, Caja registra su devolución. Si queda un saldo impago, el Administrador registra la deuda y la cuenta queda bloqueada para nuevos alquileres. Los equipos con daños pasan a `revision` al cierre y pueden entrar en F3. El detalle del ticket muestra el estado, el recibo y los importes de liquidación. Las firmas, pagos y recibos se registran como referencias internas.

## Cómo leer el diseño

Los [diagramas de flujo](doc/diagramas-flujo/) describen las responsabilidades y los recorridos. El prototipo académico en PHP aporta la idea del motor: buscar el par `flujo + proceso`, resolver la pantalla y consultar el siguiente paso. La tabla de ejemplo complementa ese modelo con destinos *sí/no* y ciclos. En el prototipo, el visualizador lee `pantalla`, aunque el SQL de muestra repite la columna `rol`. En este diseño ambos campos son distintos.

**Criterio propuesto para conciliar las referencias.** Usamos el formato tabular del ejemplo y el recorrido de los diagramas. La diferencia es funcional: en el alquiler simplificado, la falta de disponibilidad cierra el ticket; en el diagrama completo, el cliente puede cambiar de equipo o fecha. El diagrama también asigna la inspección al técnico y la deuda al administrador. Las tablas siguientes conservan esos recorridos. Los códigos de paso son propuestos y tienen alcance local a cada flujo.

## Contrato del motor

| Registro | Qué representa |
| --- | --- |
| Flujo y versión | Nombre, rol habilitado para iniciar, estado de publicación y protección. Cada ticket conserva la versión con la que comenzó. |
| `flujoproceso` | Un paso por versión. Contiene código, descripción, tipo, rol, pantalla asociada cuando hay interacción y siguiente destino lineal. |
| `flujoprocesocondicion` | Una decisión con pregunta, origen del dato o respuesta y dos destinos de la misma versión. Corresponde a la hoja de preguntas del ejemplo. |
| Instancia o ticket | Un trámite concreto, equivalente al seguimiento de `flujousuario`: número, versión, iniciador, entidad de negocio, paso vigente, resultado y fechas de apertura/cierre. |
| Tarea | Una visita a un paso que requiere atención. Registra destinatario, estado, usuario que la atendió y fechas. Volver al mismo paso crea otra tarea y conserva la anterior. |
| Historial | Secuencia de transiciones con paso origen, destino, fecha, actor, rol y respuesta cuando corresponda. Permite reconstruir cada vuelta de un ciclo. |

**Tipos propuestos:** I = inicio, P = proceso, D = decisión, F = fin. Los ciclos se expresan mediante sus destinos de retorno. La descripción del ciclo sirve para documentación y pruebas. En las tablas se muestran juntas las columnas de pasos y decisiones para seguir cada recorrido de principio a fin.

Una decisión puede leer un dato registrado (por ejemplo, el resultado de una prueba) o requerir una respuesta explícita del responsable (por ejemplo, la aprobación de un gasto). Una decisión automática avanza en la misma operación. Una humana genera una tarea si aún falta la respuesta. El rol mostrado en una decisión corresponde al carril del diagrama. Un fin registra el resultado y la fecha de cierre.

<details>
<summary><strong>Catálogo de los cuatro flujos con pasos, roles y destinos</strong></summary>

### F1 · Alquiler de equipos

[Ver diagrama](doc/diagramas-flujo/flujo-1-alquiler-de-equipos-sonido.jpeg)

| Paso | Tipo | Rol | Acción o pregunta | Siguiente | Sí | No |
| --- | --- | --- | --- | --- | --- | --- |
| p0 | I | Cliente | Solicita el alquiler | p1 | — | — |
| p1 | P | Encargado | Registra la solicitud y verifica los datos | p2 | — | — |
| p2 | D | Encargado | ¿Cliente habilitado? | — | p4 | p3 |
| p3 | F | Cliente | Solicitud rechazada | — | — | — |
| p4 | P | Encargado | Verifica disponibilidad del equipo | p5 | — | — |
| p5 | D | Encargado | ¿Equipo disponible? | — | p7 | p6 |
| p6 | P | Cliente | Elige otro equipo o fecha | p4 | — | — |
| p7 | P | Encargado | Genera contrato y cotización | p8 | — | — |
| p8 | P | Cliente | Revisa y firma el contrato | p9 | — | — |
| p9 | P | Caja | Cobra la garantía y el alquiler | p10 | — | — |
| p10 | D | Caja | ¿Pago válido? | — | p11 | p9 |
| p11 | P | Caja | Emite recibo de pago | p12 | — | — |
| p12 | P | Técnico | Prepara y revisa el equipo | p13 | — | — |
| p13 | D | Técnico | ¿Equipo en buen estado? | — | p15 | p14 |
| p14 | P | Técnico | Realiza mantenimiento | p12 | — | — |
| p15 | P | Encargado | Entrega el equipo y registra la salida | p16 | — | — |
| p16 | P | Cliente | Usa el equipo y lo devuelve | p17 | — | — |
| p17 | P | Encargado | Recibe el equipo devuelto | p18 | — | — |
| p18 | P | Técnico | Inspecciona el equipo | p19 | — | — |
| p19 | D | Técnico | ¿Equipo sin daños? | — | p21 | p20 |
| p20 | P | Técnico | Evalúa y cotiza el daño | p21 | — | — |
| p21 | P | Caja | Liquida la cuenta y determina los cargos aplicables | p22 | — | — |
| p22 | D | Caja | ¿Cliente paga los cargos? | — | p24 | p23 |
| p23 | P | Administrador | Registra la deuda y bloquea al cliente | p25 | — | — |
| p24 | P | Caja | Devuelve la garantía | p25 | — | — |
| p25 | P | Administrador | Actualiza inventario y archiva el alquiler | p26 | — | — |
| p26 | F | Administrador | Alquiler cerrado | — | — | — |

**Retornos.** Elección de otro equipo o fecha (p6 → p4), reintento de pago (p10 → p9) y nueva revisión tras mantenimiento (p14 → p12).

### F2 · Reserva para un evento

[Ver diagrama](doc/diagramas-flujo/flujo-2-reserva-de-equipo.jpeg)

| Paso | Tipo | Rol | Acción o pregunta | Siguiente | Sí | No |
| --- | --- | --- | --- | --- | --- | --- |
| p0 | I | Cliente | Pide cotización para un evento | p1 | — | — |
| p1 | P | Encargado | Revisa el evento y los equipos pedidos | p2 | — | — |
| p2 | D | Encargado | ¿Equipos disponibles? | — | p4 | p3 |
| p3 | P | Cliente | Propone otra fecha | p1 | — | — |
| p4 | P | Encargado | Envía cotización detallada | p5 | — | — |
| p5 | P | Cliente | Revisa y responde a la cotización | p6 | — | — |
| p6 | D | Encargado | ¿Cliente aceptó? | — | p8 | p7 |
| p7 | F | Cliente | Cotización rechazada | — | — | — |
| p8 | P | Caja | Cobra anticipo del 50 % | p9 | — | — |
| p9 | D | Caja | ¿Anticipo pagado? | — | p12 | p10 |
| p10 | P | Encargado | Libera equipos y anula la reserva | p11 | — | — |
| p11 | F | Cliente | Reserva anulada | — | — | — |
| p12 | P | Caja | Emite recibo del anticipo | p13 | — | — |
| p13 | P | Encargado | Confirma la reserva y bloquea los equipos | p14 | — | — |
| p14 | P | Cliente | Recibe confirmación | p15 | — | — |
| p15 | F | Cliente | Reserva confirmada | — | — | — |

**Retornos.** Si falta disponibilidad, la nueva fecha del cliente vuelve a revisión (p3 → p1).

### F3 · Mantenimiento y reparación

[Ver diagrama](doc/diagramas-flujo/flujo-3-mantenimiento-reparacion-equipo.jpeg)

| Paso | Tipo | Rol | Acción o pregunta | Siguiente | Sí | No |
| --- | --- | --- | --- | --- | --- | --- |
| p0 | I | Encargado | Detecta equipo con falla | p1 | — | — |
| p1 | P | Encargado | Registra la falla y retira el equipo | p2 | — | — |
| p2 | P | Técnico | Diagnostica la falla | p3 | — | — |
| p3 | D | Técnico | ¿La falla tiene reparación? | — | p4 | p11 |
| p4 | P | Técnico | Cotiza repuestos y mano de obra | p5 | — | — |
| p5 | D | Administrador | ¿Aprueba el gasto? | — | p6 | p11 |
| p6 | P | Técnico | Repara el equipo | p7 | — | — |
| p7 | P | Técnico | Prueba el equipo reparado | p8 | — | — |
| p8 | D | Técnico | ¿Prueba superada? | — | p9 | p6 |
| p9 | P | Encargado | Reingresa el equipo al inventario | p10 | — | — |
| p10 | F | Encargado | Equipo disponible | — | — | — |
| p11 | P | Administrador | Autoriza la baja del equipo | p12 | — | — |
| p12 | P | Administrador | Registra la baja y actualiza inventario | p13 | — | — |
| p13 | F | Administrador | Equipo dado de baja | — | — | — |

**Retornos.** Una prueba fallida devuelve el equipo a reparación (p8 → p6).

### F4 · Registro y verificación de cliente

[Ver diagrama](doc/diagramas-flujo/flujo-4-registro-verificacion-cliente-nuevo.jpeg)

| Paso | Tipo | Rol | Acción o pregunta | Siguiente | Sí | No |
| --- | --- | --- | --- | --- | --- | --- |
| p0 | I | Cliente | Solicita registrarse para alquilar | p1 | — | — |
| p1 | P | Cliente | Presenta CI y completa el formulario | p2 | — | — |
| p2 | P | Encargado | Revisa los documentos | p3 | — | — |
| p3 | D | Encargado | ¿Documentos completos? | — | p5 | p4 |
| p4 | P | Cliente | Completa los documentos faltantes | p2 | — | — |
| p5 | P | Encargado | Consulta la lista de morosos | p6 | — | — |
| p6 | D | Encargado | ¿Figura como moroso? | — | p7 | p9 |
| p7 | P | Administrador | Evalúa el caso del cliente | p8 | — | — |
| p8 | D | Administrador | ¿Autoriza con garantía extra? | — | p9 | p13 |
| p9 | P | Encargado | Registra al cliente con la garantía que corresponda | p10 | — | — |
| p10 | P | Encargado | Genera el código de cliente | p11 | — | — |
| p11 | P | Cliente | Recibe su código | p12 | — | — |
| p12 | F | Cliente | Cliente registrado | — | — | — |
| p13 | F | Administrador | Cliente rechazado | — | — | — |

**Retornos.** La subsanación devuelve los documentos al encargado para una nueva revisión (p4 → p2).

</details>

## Del formulario a la siguiente bandeja

1. Al ingresar, el sistema identifica al usuario y su rol. **Iniciar nuevo proceso** muestra tarjetas con los flujos publicados que ese usuario puede iniciar.
2. Desde **Bandeja de entrada**, el usuario abre una tarea. La cabecera muestra ticket, flujo, proceso y usuario. La clave de pantalla vincula el proceso con un formulario registrado y su validación en el servidor.
3. Al enviar, FastAPI verifica la asignación y que la tarea siga pendiente. En una transacción de PostgreSQL guarda los datos de negocio, cierra la tarea, registra la transición y crea el siguiente pendiente o cierra el ticket. Dos envíos de la misma tarea deben producir un único avance.
4. **Bandeja de salida** consulta las atenciones registradas. El envío quita la tarea de la entrada y la deja visible en salida. Si el siguiente paso corresponde al mismo rol, aparecerá como una tarea distinta. Volver a una pantalla para consultar el historial conserva el estado del ticket.
5. Tras confirmar la transacción, FastAPI distribuye por Redis un aviso de actualización a las cuentas y roles afectados. Los navegadores autenticados reciben el aviso por SSE en `GET /eventos` y vuelven a consultar la API. Si Redis falla, los trámites siguen registrándose en PostgreSQL. El panel concilia al reconectarse y realiza una consulta de respaldo cada 30 segundos mientras está visible.

La campana reconstruye sus avisos con `GET /avisos` a partir de las tareas pendientes en PostgreSQL. Las lecturas se guardan por cuenta con `POST /avisos/{tarea_id}/leer` y `POST /avisos/leer-todos`. Redis transmite la señal de que hubo un cambio, y la API comprueba el acceso a las tareas al consultar o marcar avisos.

La propuesta para **Cliente** es una cuenta con acceso a sus propios trámites. En los roles internos, la entrada se comparte por rol hasta que alguien atiende la tarea. La salida identifica siempre al usuario que realizó la atención. La interfaz usará navegación lateral, formularios con etiquetas visibles e indicadores de rol, estado y protección.

## Administración

Los cuatro flujos documentados contienen decisiones y son de solo lectura. El administrador puede consultar sus pasos y ramas. La API aplica la protección a la definición completa, incluidos sus procesos y condiciones.

En Swagger, inicia sesión como administrador y abre **Administración de flujos**. `GET /admin/flujos` lista las definiciones y `GET /admin/flujos/{flujo}?version=1` permite consultar versiones anteriores. Las escrituras requieren `X-Workflow-Request: workflow`.

Para publicar un flujo lineal usa `POST /admin/flujos` con un cuerpo como este:

```json
{
  "flujo": "revision_inventario",
  "nombre": "Revisión de inventario",
  "rol_inicio": "encargado",
  "pasos": [
    {"descripcion": "Registrar observaciones", "rol": "encargado", "pantalla": "nota"},
    {"descripcion": "Confirmar revisión", "rol": "administrador", "pantalla": "confirmacion"}
  ],
  "resultado": "Revisión completada"
}
```

El orden de `pasos` determina el recorrido. La API genera el inicio, los destinos y el fin. El usuario del rol inicial encontrará el flujo en `GET /flujos` y podrá iniciar un ticket sin cuerpo. Para atender una tarea de tipo `nota`, envía `{"nota":"Observación"}`. Para una tarea de confirmación, envía `{}`.

`PUT /admin/flujos/{flujo}` recibe la misma definición sin el campo `flujo` y publica una versión nueva para futuros tickets. `DELETE /admin/flujos/{flujo}` elimina un flujo sin historial. Cuando tiene tickets, lo archiva y permite que los tickets existentes terminen con su versión original.

## Arquitectura y herramientas previstas

| Componente | Elección y responsabilidad |
| --- | --- |
| Interfaz web | Next.js y TypeScript para login, bandejas, selector, formularios e interfaz de administración. Tailwind CSS para los estilos, React Hook Form y Zod para la validación del lado del cliente. |
| API | FastAPI y Pydantic. Backend modular con autenticación mediante sesión y cookie HttpOnly, autorización por rol y titularidad, motor de transiciones y servicios de negocio. |
| Persistencia | PostgreSQL, SQLAlchemy y Alembic para relaciones, transacciones y migraciones. Los módulos de clientes, equipos, reservas, alquileres, pagos, devoluciones y mantenimiento vinculan sus registros al ticket correspondiente. |
| Notificaciones | Redis Pub/Sub y SSE para avisos de cambios. PostgreSQL conserva las tareas y sus transiciones. La caché de definiciones se contempla para una entrega posterior. |
| Entorno | Docker obligatorio desde la primera entrega técnica. Docker Compose reunirá web, API, worker, PostgreSQL y Redis. Un volumen persistente conservará los datos de PostgreSQL. |
| Verificación | Pytest para reglas y transiciones, pruebas de integración con PostgreSQL y Redis, y Playwright para recorrer las bandejas con sesiones de distintos roles. |

## Plan de implementación y criterios de aceptación

| Fase | Entrega | Cómo se valida |
| --- | --- | --- |
| 1. Contrato funcional | Acordar los recorridos anteriores y completar por paso la pantalla, campos, validaciones, regla de decisión y cambios de negocio. | Cada rama tiene un destino y cada acción humana tiene un responsable y una pantalla. |
| 2. Base técnica | Crear servicios Docker Compose, migración inicial, sesiones y usuarios de prueba por rol. | El entorno arranca desde un clon limpio y permite iniciar sesión con cada rol. |
| 3. Primer recorrido completo | Implementar el motor y F4, desde la solicitud hasta el cierre, con entrada, salida e historial. | Un documento faltante vuelve al cliente y regresa a revisión bajo el mismo ticket. Se verifican registro, garantía extra y rechazo. |
| 4. Inventario y operaciones | Incorporar F3 para disponibilidad técnica, F2 para reservas por fecha y F1 para alquiler, entrega y liquidación. | Se prueban las dos ramas de cada decisión, todos los retornos y finales, y el conflicto entre dos solicitudes sobre el mismo equipo y periodo. |
| 5. Administración de flujos | Publicar flujos lineales, gestionar versiones y proteger los cuatro predefinidos. | Un flujo nuevo se ejecuta mediante el mismo motor. Los intentos de editar o eliminar uno protegido se rechazan también en la API. |
| 6. Notificaciones y aceptación | Probar avisos en vivo, concurrencia, reconexión y permisos. Documentar arranque y datos iniciales. | Dos usuarios que envían la misma tarea generan una sola transición. El siguiente rol recibe el pendiente, y una sesión reconectada recupera la bandeja correcta. |

### Decisiones de negocio por cerrar en la fase 1

- **Atención del cliente.** Confirmar si el cliente ingresará con cuenta propia o si el encargado registrará sus acciones en mostrador. Esto determina la asignación de tareas y la autoría del historial.
- **Disponibilidad y reserva.** Precisar cuándo empieza y vence una retención provisional antes del anticipo del 50 %. El diagrama indica liberar equipos al anular y bloquearlos al confirmar.
- **Caja y cierre.** Definir qué acredita un pago válido, cómo se aplica la garantía ante daños o deuda y cómo se cierra una liquidación con saldo cero.
- **Formularios y decisiones.** Acordar qué datos y documentos exige cada pantalla, cuáles decisiones calcula el sistema y qué aprobaciones deben quedar firmadas por un usuario.
