# draugrgen
> draugrgen is a simple python script to help with the creation of hook functions for use within draugr / crystal palace

## background
[crystal palace](https://tradecraftgarden.org/index.html) has capabilities to perform function hooking to redirect DFR calls to a user-defined function. one of the main applications for this is call stack spoofing, as crystal palace loaders will often run from unbacked memory. [draugr](https://github.com/NtDallas/Draugr) is a call stack spoofing implementation which requires a specific function definition format to setup arguments which are passed to an assembly stub. generating the function definitions is a very manual task and who wants to be searching through msdn?

example draugr function and DFR definition for hooked function:
```
DECLSPEC_IMPORT HINTERNET WINAPI WINHTTP$WinHttpOpen(LPCWSTR pszAgentW, DWORD dwAccessType, LPCWSTR pszProxyW, LPCWSTR pszProxyBypassW, DWORD dwFlags);
WINBASEAPI HINTERNET WINAPI _WinHttpOpen(LPCWSTR pszAgentW, DWORD dwAccessType, LPCWSTR pszProxyW, LPCWSTR pszProxyBypassW, DWORD dwFlags) {
    FUNCTION_CALL call = {0};

    call.function = (PVOID)(WINHTTP$WinHttpOpen);
    call.args = 5;

    call.args[0] = (ULONG_PTR)(pszAgentW);
    call.args[1] = (ULONG_PTR)(dwAccessType);
    call.args[2] = (ULONG_PTR)(pszProxyW);
    call.args[3] = (ULONG_PTR)(pszProxyBypassW);
    call.args[4] = (ULONG_PTR)(dwFlags);

    return (BOOL)spoof_call(&call);
}
```

once the hooked function has been compiled into an object file, crystal palace can reference it within a spec file like so:
```
x64:
    load "loader.o"
        make pic +gofirst +optimize

    load "hooks.o"
        merge

    attach "WINHTTP$WinHttpOpen"   "_WinHttpOpen"

    export
```

## usage
```
git clone https://github.com/ziggoon/draugrgen --recurse-submodules
cd draugrgen
python gen.py -f WinHttpOpen,WinHttpOpenRequest -d WinHttp
```

## help
```
usage: gen.py [-h] [-f FUNCS] [-d DLLS]

win32 api parser + draugr stub generator

options:
  -h, --help         show this help message and exit
  -f, --funcs FUNCS  comma-separated list of win32 apis to parse
  -d, --dlls DLLS    comma-separated list of dlls to search for api definitions in
```
