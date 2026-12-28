#pragma once
// 1) Redirect English voice .wem reads to the silent copies (originals untouched).
// 2) Start the Thai dub engine with the game and end it when the game exits.
#include <windows.h>
#include <atomic>
#include <string>
#include "MinHook.h"

namespace dub_mod {

#define DUB_ROOT L"C:\\Users\\admins\\Desktop\\GoW_ThaiDub"

using CreateFileWFn = HANDLE (WINAPI*)(LPCWSTR, DWORD, DWORD, LPSECURITY_ATTRIBUTES, DWORD, DWORD, HANDLE);
inline CreateFileWFn g_createFile = nullptr;
inline std::atomic<unsigned> g_redirected{0};

inline HANDLE WINAPI CreateFileHook(LPCWSTR name, DWORD access, DWORD share, LPSECURITY_ATTRIBUTES sa,
                                    DWORD disposition, DWORD flags, HANDLE templ) {
    if (name && disposition == OPEN_EXISTING && !(access & GENERIC_WRITE)) {
        const size_t len = wcslen(name);
        if (len > 4 && _wcsicmp(name + len - 4, L".wem") == 0) {
            std::wstring path(name);
            for (auto& c : path) if (c == L'/') c = L'\\';
            std::wstring lower(path);
            CharLowerBuffW(&lower[0], static_cast<DWORD>(lower.size()));
            const std::wstring key = L"sound\\pc_le\\english(us)\\";
            const size_t at = lower.find(key);
            if (at != std::wstring::npos) {
                path.insert(at + key.size() - 1, L".silent");
                if (GetFileAttributesW(path.c_str()) != INVALID_FILE_ATTRIBUTES) {
                    ++g_redirected;
                    return g_createFile(path.c_str(), access, share, sa, disposition, flags, templ);
                }
            }
        }
    }
    return g_createFile(name, access, share, sa, disposition, flags, templ);
}

inline bool InstallMute() {
    HMODULE kernel = GetModuleHandleW(L"kernelbase.dll");
    void* target = kernel ? reinterpret_cast<void*>(GetProcAddress(kernel, "CreateFileW")) : nullptr;
    return target
        && MH_CreateHook(target, reinterpret_cast<void*>(&CreateFileHook),
                         reinterpret_cast<void**>(&g_createFile)) == MH_OK
        && MH_EnableHook(target) == MH_OK;
}

// The job handle stays open for the life of the game, so Windows ends the engine with it.
inline bool StartEngine() {
    HANDLE job = CreateJobObjectW(nullptr, nullptr);
    if (!job) return false;
    JOBOBJECT_EXTENDED_LIMIT_INFORMATION info{};
    info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
    SetInformationJobObject(job, JobObjectExtendedLimitInformation, &info, sizeof(info));

    SECURITY_ATTRIBUTES inherit{sizeof(inherit), nullptr, TRUE};
    HANDLE log = CreateFileW(DUB_ROOT L"\\logs\\dub_engine_live.log", GENERIC_WRITE,
                             FILE_SHARE_READ, &inherit, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (log == INVALID_HANDLE_VALUE) return false;

    wchar_t command[] = L"\"" DUB_ROOT L"\\runtime\\venv\\Scripts\\python.exe\" -u \""
                        DUB_ROOT L"\\engine\\live_dub_full.py\"";
    STARTUPINFOW si{};
    si.cb = sizeof(si);
    si.dwFlags = STARTF_USESTDHANDLES;
    si.hStdOutput = log;
    si.hStdError = log;
    PROCESS_INFORMATION pi{};
    const BOOL ok = CreateProcessW(nullptr, command, nullptr, nullptr, TRUE,
                                   CREATE_NO_WINDOW | CREATE_SUSPENDED, nullptr, DUB_ROOT, &si, &pi);
    CloseHandle(log);
    if (!ok) return false;
    AssignProcessToJobObject(job, pi.hProcess);
    ResumeThread(pi.hThread);
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    return true;
}

} // namespace dub_mod
