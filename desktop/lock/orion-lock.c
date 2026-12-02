/*
 * ORION OS — orion-lock: helper de autenticacion para el bloqueo de pantalla.
 *
 * Se instala setuid root (0755 root:root + bit SUID) porque pam_unix necesita
 * leer /etc/shadow. El binario NO acepta nombre de usuario: autentica al usuario
 * real que lo invoca (getuid()), de modo que no sirve para probar credenciales
 * de otras cuentas.
 *
 * Protocolo: la contraseña llega por stdin (una linea) y el resultado es el exit
 * code (0 = autenticado). El motivo del rechazo se escribe en stderr.
 *
 * Compila con: cc -O2 -o orion-lock orion-lock.c -lpam
 */

#define _GNU_SOURCE

#include <pwd.h>
#include <security/pam_appl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

struct conversation_data {
    const char *password;
};

static int conversation(int count, const struct pam_message **messages,
                        struct pam_response **responses, void *data)
{
    const struct conversation_data *conv_data = (const struct conversation_data *)data;
    if (count <= 0 || messages == NULL || responses == NULL || conv_data == NULL)
        return PAM_CONV_ERR;

    struct pam_response *reply = calloc((size_t)count, sizeof(struct pam_response));
    if (reply == NULL)
        return PAM_BUF_ERR;

    for (int i = 0; i < count; ++i) {
        switch (messages[i]->msg_style) {
        case PAM_PROMPT_ECHO_OFF:
            reply[i].resp = strdup(conv_data->password);
            break;
        case PAM_PROMPT_ECHO_ON:
            reply[i].resp = strdup(getpwuid(getuid())->pw_name);
            break;
        case PAM_ERROR_MSG:
            if (messages[i]->msg != NULL)
                fprintf(stderr, "%s\n", messages[i]->msg);
            reply[i].resp = NULL;
            break;
        case PAM_TEXT_INFO:
            reply[i].resp = NULL;
            break;
        default:
            free(reply[i].resp);
            free(reply);
            return PAM_CONV_ERR;
        }
        if ((messages[i]->msg_style == PAM_PROMPT_ECHO_OFF
             || messages[i]->msg_style == PAM_PROMPT_ECHO_ON)
            && reply[i].resp == NULL) {
            free(reply);
            return PAM_BUF_ERR;
        }
    }

    *responses = reply;
    return PAM_SUCCESS;
}

int main(void)
{
    char *password = NULL;
    size_t capacity = 0;
    const ssize_t length = getline(&password, &capacity, stdin);
    if (length <= 0) {
        fprintf(stderr, "sin contraseña en stdin\n");
        free(password);
        return 2;
    }
    while (length > 0 && (password[length - 1] == '\n' || password[length - 1] == '\r'))
        password[length - 1] = '\0';

    const struct passwd *pw = getpwuid(getuid());
    if (pw == NULL) {
        fprintf(stderr, "no se pudo resolver el usuario real (uid=%u)\n", (unsigned)getuid());
        memset(password, 0, capacity);
        free(password);
        return 2;
    }

    struct conversation_data conv_data = {.password = password};
    struct pam_conv conv = {.conv = conversation, .appdata_ptr = &conv_data};

    pam_handle_t *handle = NULL;
    int status = pam_start("orion-lock", pw->pw_name, &conv, &handle);
    if (status != PAM_SUCCESS) {
        fprintf(stderr, "pam_start: %s\n", pam_strerror(handle, status));
        memset(password, 0, capacity);
        free(password);
        return 2;
    }

    status = pam_authenticate(handle, PAM_SILENT);
    if (status == PAM_SUCCESS)
        status = pam_acct_mgmt(handle, PAM_SILENT);

    if (status != PAM_SUCCESS) {
        fprintf(stderr, "pam_authenticate: %s\n", pam_strerror(handle, status));
        pam_end(handle, status);
        memset(password, 0, capacity);
        free(password);
        return 1;
    }

    pam_end(handle, PAM_SUCCESS);
    memset(password, 0, capacity);
    free(password);
    puts("OK");
    return 0;
}
