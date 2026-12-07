#pragma once
// op2_crash.hpp - crash diagnostics for the mission DLL.
//
// Two layers, both writing the fault to the log so a crash leaves a breadcrumb instead of a silent death:
//   1) SEH guards (op2::crash::guard) wrap the engine entry points (InitProc / AIProc). A structured exception
//      (access violation, etc.) is logged with its code + faulting address, then SWALLOWED so the game keeps
//      running (the entry point just returns) instead of taking the whole process down.
//   2) A process-wide unhandled-exception filter (SetUnhandledExceptionFilter) catches faults outside those
//      guards - e.g. inside an engine-invoked trigger callback - and logs them as a last resort.
//      The filter installed before ours (OPU / Parfait crash handler) is remembered: our filter logs the fault and
//      then hands it on (EXCEPTION_CONTINUE_SEARCH), and uninstallHandler() restores it at DLL_PROCESS_DETACH, so the
//      process-wide filter never points into an unloaded mission DLL (editor#66, op2-ki#55).
//      Der vorige Filter (OPU/Parfait) bleibt erhalten: unser Filter schreibt den Absturz ins Log und reicht ihn
//      weiter; uninstallHandler() stellt ihn beim Entladen wieder her.
//
// KERNEL32-only; no <windows.h> (keeps the DLL's import table lean). The
// minimal EXCEPTION_RECORD/POINTERS layouts below match the x86 ABI so we can read the code + address without
// pulling in the Windows headers.
//
// SEH (__try/__except) is MSVC-only. MinGW cross-builds get no-op stubs that simply call fn() directly.

#include "op2_log.hpp"

namespace op2::crash {

#ifdef _MSC_VER

#include <excpt.h>            // __try/__except + GetExceptionInformation

// Head of the x86 EXCEPTION_RECORD - enough for the exception code + faulting instruction address.
struct ExceptionRecord  { unsigned long code; unsigned long flags; void* pNext; void* address; };
struct ExceptionPointers { ExceptionRecord* record; void* context; };

#ifndef _WINDOWS_   // <windows.h> already declares it (clang-cl rejects the void* redeclaration)
extern "C" __declspec(dllimport) void* __stdcall SetUnhandledExceptionFilter(void* filter);
#endif

/// Log a fault (exception code + faulting address). Returns EXCEPTION_EXECUTE_HANDLER (1) so it can double as
/// an SEH filter expression.
/// Wo der Code gerade war (z.B. die Aufbau-KI setzt den Namen ihres Teilschritts) -- steht im Crash-Log mit.
/// Where the code currently is (e.g. the building AI sets its sub-step name) -- included in the crash log.
inline const char* g_hinweis = nullptr;

inline long report(const char* where, ExceptionPointers* ep) {
  const unsigned long code = (ep && ep->record) ? ep->record->code    : 0UL;
  void* const         addr = (ep && ep->record) ? ep->record->address : nullptr;
  op2::log::linef("!!!!!!!! CRASH in %s : exception 0x%08lX at %p (zuletzt: %s) !!!!!!!!", where, code, addr,
                  g_hinweis ? g_hinweis : "-");
  return 1;  // EXCEPTION_EXECUTE_HANDLER
}

/// Der Filter vor unserem (OPU/Parfait) -- bekommt jeden Absturz weiter. / The filter before ours (OPU/Parfait).
typedef long (__stdcall *FilterFn)(void*);
inline FilterFn g_vorher = nullptr;

/// Process-wide last-chance filter (catches faults outside the SEH guards, e.g. in trigger callbacks): log the fault,
/// then pass it on to the previous filter (OPU/Parfait). Without one: EXCEPTION_CONTINUE_SEARCH (0), the system's
/// default handling.
inline long __stdcall unhandledFilter(void* exceptionPointers) {
  report("unhandled exception", reinterpret_cast<ExceptionPointers*>(exceptionPointers));
  return g_vorher ? g_vorher(exceptionPointers) : 0;
}

inline FilterFn setFilter(FilterFn f) {
#ifdef _WINDOWS_
  return reinterpret_cast<FilterFn>(SetUnhandledExceptionFilter(reinterpret_cast<LPTOP_LEVEL_EXCEPTION_FILTER>(f)));
#else
  return reinterpret_cast<FilterFn>(SetUnhandledExceptionFilter(reinterpret_cast<void*>(f)));
#endif
}

/// Install the unhandled-exception filter and remember the previous one. Call once at DLL attach.
inline void installHandler() {
  const FilterFn vorher = setFilter(&unhandledFilter);
  if (vorher != &unhandledFilter) g_vorher = vorher;   // doppelt installiert: nicht auf uns selbst verketten
}

/// Restore the previous filter. Call at DLL_PROCESS_DETACH -- otherwise the process-wide filter would point into the
/// unloaded mission DLL. Hat inzwischen jemand anderes einen Filter gesetzt, bleibt dessen Filter stehen.
inline void uninstallHandler() {
  const FilterFn aktuell = setFilter(g_vorher);
  if (aktuell != &unhandledFilter) setFilter(aktuell);   // not ours any more: put it back
  g_vorher = nullptr;
}

/// Run fn() under an SEH guard: a structured exception is logged, then swallowed so the game keeps running.
/// The wrapper holds no C++ objects needing unwinding, so __try is permitted here (the C++ work lives in fn).
inline void guard(const char* where, void (*fn)()) {
  __try {
    fn();
  } __except (report(where, reinterpret_cast<ExceptionPointers*>(GetExceptionInformation()))) {
    // already logged in the filter expression; swallow and let the game continue
  }
}

#else // MinGW cross-compile: SEH not available, use no-op stubs
inline const char* g_hinweis = nullptr;   // siehe oben (hier ohne Wirkung)

inline void installHandler() {}
inline void uninstallHandler() {}

inline void guard(const char* /*where*/, void (*fn)()) {
  fn();
}

#endif // _MSC_VER

} // namespace op2::crash
