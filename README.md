# Bot de convocatorias UNAL - Facultad de Minas

Bot de notificaciones diseñado específicamente para la [página de convocatorias estudiantiles de la Facultad de Minas](https://medellin.unal.edu.co/convocatorias_estudiantes/Home.php?action=Mostrarcarpeta&unidad=MINAS&repo_id=e086f3d8-ed72-4333-a12c-6f2ceb0524bf) de la Universidad Nacional de Colombia, sede Medellín. Puede utilizarse con las convocatorias de otras dependencias de la UNAL que tengan la misma estructura en su página, ajustando el enlace y los textos de las notificaciones.

## Configuración

Para el envío de correos se necesita una cuenta de Gmail con App Password.

Crear un archivo `.env` a partir de `.env.example` y configurar las siguientes variables:

| Variable | Descripción |
| --- | --- |
| `TXT_FILE_NAME` | Archivo del historial de convocatorias (`call_history.txt`). |
| `BOT_EMAIL` | Correo de Gmail del bot. |
| `BOT_PASSWORD` | Contraseña de aplicación de Gmail. |
| `URL` | URL de la página de convocatorias. |
| `RECIPIENTS` | Correos de los destinatarios separados por comas. |

Para ejecutar el bot en GitHub Actions, configurar `BOT_EMAIL`, `BOT_PASSWORD` y `RECIPIENTS` como repository secrets, y `TXT_FILE_NAME` y `URL` como repository variables.
