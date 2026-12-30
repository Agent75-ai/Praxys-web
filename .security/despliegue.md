# Activación y verificación

## Rama main

El archivo [proteccion-main.json](proteccion-main.json) se importa en [Rulesets del repositorio](https://github.com/Agent75-ai/Praxys-web/settings/rules) desde New ruleset → Import a ruleset. Revisá el destino y confirmá con Create. El archivo por sí solo es una plantilla.

La regla bloquea el borrado de main y las actualizaciones forzadas. Cada cambio entra mediante una solicitud de incorporación (pull request), con la rama actualizada y las conversaciones resueltas. Exige la aprobación automática de static y credentials de GitHub Actions. Un único responsable puede completar el proceso porque el mínimo de revisores externos es cero. La verificación de producción se ejecuta después del despliegue.

Para comprobar el estado abrí [las reglas activas](https://github.com/Agent75-ai/Praxys-web/rules) y verificá que se aplican a main. Las futuras modificaciones de este repositorio deben preservar los dos nombres de los controles o actualizar la regla a la vez.

## Respuestas HTTPS

La plantilla [cloudflare-headers.json](cloudflare-headers.json) es para una zona que ya usa Cloudflare como proxy HTTPS. Conservá el origen, la validación estricta del certificado, HSTS y los registros de correo. La plantilla se limita al dominio de Praxys y a www. Aplica el control de tipo MIME a todos los recursos y las otras cuatro cabeceras al HTML, incluidas las páginas de error.

En una zona con reglas existentes, incorporá solo las dos reglas de la lista rules a la fase http_response_headers_transform, respetando las demás reglas. Reservá la creación del conjunto completo para una zona que carezca de esa fase. Revisá primero las reglas que toquen las mismas cabeceras. [Documentación del proveedor](https://developers.cloudflare.com/rules/transform/response-header-modification/create-api/).

GitHub Pages publica los archivos estáticos. Un cambio del servicio que entrega las respuestas requiere una decisión aparte sobre el dominio y el certificado. El equivalente en otros proveedores está en [cloudflare-response-headers.txt](cloudflare-response-headers.txt).

## Estado real

En [Praxys security checks](https://github.com/Agent75-ai/Praxys-web/actions/workflows/security-check.yml), abrí la última ejecución de main. La tarea production distingue la integridad de los archivos de los ajustes del servidor. La activación de las cabeceras se confirma cuando el informe indica cero pendientes. La tarea credentials publica solo recuentos. Ante un hallazgo nuevo, revocá o rotá la credencial en su servicio de origen y revisá el caso en privado.
