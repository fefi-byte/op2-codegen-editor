/* Ersatz-icuuc.dll NUR fuer den Wine-Bauprefix des Forgejo-Runners.
 * Qt6Core (PySide6 6.12) importiert icuuc.dll aus Windows 10 1903+; Wine hat
 * keine. Qt nutzt daraus nur die ucnv_*-Zeichensatzwandler fuer exotische
 * Codecs; ucnv_open meldet hier "nicht vorhanden", Qt faellt dann auf seine
 * eingebauten Codecs zurueck. Die DLL liegt nur in system32 des Prefix und
 * kommt NICHT in die ZIP (auf echtem Windows gilt das System-ICU).
 *
 * Stand-in icuuc.dll ONLY for the runner's Wine build prefix: Qt6Core imports
 * the Windows 10 system ICU, which Wine lacks. ucnv_open reports "not found";
 * Qt then uses its built-in codecs. Never shipped in the ZIP. */
#define EXPORT __declspec(dllexport)
typedef int UErrorCode;
#define U_FILE_ACCESS_ERROR 4

EXPORT void *ucnv_open(const char *name, UErrorCode *err)
{
    (void)name;
    if (err && *err <= 0)
        *err = U_FILE_ACCESS_ERROR;
    return 0;
}
EXPORT int ucnv_countAvailable(void) { return 0; }
EXPORT const char *ucnv_getAvailableName(int n) { (void)n; return 0; }

/* Ohne Wandler werden die uebrigen nie aufgerufen; sie tun nichts.
 * Without a converter the rest are never called; they do nothing. */
#define STUB(n) EXPORT void *n(void) { return 0; }
STUB(ucnv_close)
STUB(UCNV_FROM_U_CALLBACK_SUBSTITUTE)
STUB(UCNV_TO_U_CALLBACK_SUBSTITUTE)
STUB(ucnv_reset)
STUB(ucnv_getMaxCharSize)
STUB(ucnv_getName)
STUB(ucnv_getToUCallBack)
STUB(ucnv_getFromUCallBack)
STUB(ucnv_setToUCallBack)
STUB(ucnv_setFromUCallBack)
STUB(ucnv_cbToUWriteUChars)
STUB(ucnv_toUnicode)
STUB(ucnv_cbFromUWriteUChars)
STUB(ucnv_toUCountPending)
STUB(ucnv_fromUCountPending)
STUB(ucnv_getStandardName)
STUB(ucnv_fromUnicode)
