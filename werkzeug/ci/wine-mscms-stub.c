/* Ersatz-mscms.dll NUR fuer den Wine-Prefix des Forgejo-Runners (EXE-Starttest).
 * Qts qwindows.dll (PySide6 6.12) ruft WcsCreateIccProfile auf, das Wine 10
 * nicht kennt (Abbruch). Hier schlagen alle vier von Qt genutzten Aufrufe
 * fehl, Qt arbeitet dann ohne Farbprofil (sRGB). Wines eigene DLLs nutzen
 * mscms nicht. Kommt NICHT in die ZIP (auf Windows gilt das System-mscms).
 *
 * Stand-in mscms.dll ONLY for the runner's Wine prefix (EXE smoke test): Qt's
 * qwindows.dll calls WcsCreateIccProfile, which Wine 10 lacks. All four calls
 * Qt uses fail here; Qt then runs without a colour profile. Never shipped. */
#define EXPORT __declspec(dllexport)
typedef void *HPROFILE;
typedef int BOOL;

EXPORT HPROFILE OpenColorProfileW(void *profile, unsigned access, unsigned share,
                                  unsigned creation)
{
    (void)profile; (void)access; (void)share; (void)creation;
    return 0;
}
EXPORT BOOL GetColorProfileFromHandle(HPROFILE p, unsigned char *buf, unsigned *size)
{
    (void)p; (void)buf;
    if (size)
        *size = 0;
    return 0;
}
EXPORT HPROFILE WcsCreateIccProfile(HPROFILE p, unsigned options)
{
    (void)p; (void)options;
    return 0;
}
EXPORT BOOL CloseColorProfile(HPROFILE p)
{
    (void)p;
    return 1;
}
