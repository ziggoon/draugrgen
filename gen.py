#!/usr/bin/env python

import argparse
import json
import sys

def generate_function_stub(func_name: str, dll: str, return_type: str, args: list) -> str:
    arg_names = []
    for arg in args:
        if isinstance(arg.get('type'), dict):
            name = arg['type'].get('name') or arg.get('name')
        else:
            name = arg.get('name') or f"arg{len(arg_names)}"
        arg_names.append(name)

    assignments = []
    for i, name in enumerate(arg_names):
        line = f"call.args[{i}] = (ULONG_PTR)({name});"
        assignments.append(line)

    args_formatted = [
        f"{arg['type']['type'] if isinstance(arg['type'], dict) else arg['type']} "
        f"{arg.get('name') or arg['type']['name']}"
        for arg in args
    ]

    dfr_name = f"{dll.upper()}${func_name}"
    args_str = ', '.join(args_formatted)
    spoofed_args = "\n    ".join(assignments)

    function_definition_stub = f'''
DECLSPEC_IMPORT {return_type} WINAPI {dfr_name}({args_str});
WINBASEAPI {return_type} WINAPI _{func_name}({args_str}) {{
    FUNCTION_CALL call = {{0}};

    call.function = (PVOID)({dfr_name});
    call.args = {len(args_formatted)};

    {spoofed_args}

    return (BOOL)spoof_call(&call);
}}
    '''

    return function_definition_stub


def generator_draugr_stubs(funcs: str, dlls: str):
    stubs = []
    win32_apis: list[str] = funcs.split(",")
    dlls_to_search: list[str] = dlls.split(",")
   
    tracker = dict()
    for api in win32_apis:
        tracker[api] = False

    for dll in dlls_to_search:
        dll_definition_path = f"windows_sdk_data/data/{dll.lower()}.json"
        with open(dll_definition_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        funcs_in_dll = [item for item in data if item.get("data_type") == "FuncDecl"]

        for api in win32_apis:
            for func in funcs_in_dll:
                if func.get("type").get("name").lower() == api.lower():
                    return_type = func.get("type").get("type")
                    args = func.get("arguments")
                    stub = generate_function_stub(api, dll, return_type, args)
                    stubs.append(stub)
            f.close()

    with open("stubs.txt", "w") as f:
        for stub in stubs:
            f.write(stub)
        f.close()

    return False


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="win32 api parser + draugr stub generator")
    parser.add_argument("-f", "--funcs", type=str, help="comma-separated list of win32 apis to parse", default="")
    parser.add_argument("-d", "--dlls", type=str, help="comma-separated list of dlls to search for api definitions in", default="")

    args = parser.parse_args()

    if args.funcs == "":
        print("must enter >= 1 win32 api to parse")
        sys.exit(1)

    if generator_draugr_stubs(args.funcs, args.dlls):
        print("successfully generated stubs")
        sys.exit(0)
    else:
        print("successfully generated stubs")
        sys.exit(1)
