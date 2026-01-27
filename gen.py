#!/usr/bin/env python

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

class Colors:
    """ANSI color codes for terminal output."""
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    RED = '\033[91m'
    BLUE = '\033[94m'
    RESET = '\033[0m'
    BOLD = '\033[1m'

def colorize(text: str, color: str) -> str:
    """Add color to text if stdout is a TTY."""
    if sys.stdout.isatty():
        return f"{color}{text}{Colors.RESET}"
    return text

def generate_function_stub(func_name: str, dll: str, return_type: str, args: list) -> str:
    """Generate a Draugr-compatible function stub for call stack spoofing."""
    arg_names = []
    for i, arg in enumerate(args):
        if isinstance(arg.get('type'), dict):
            name = arg['type'].get('name') or arg.get('name') or f"arg{i}"
        else:
            name = arg.get('name') or f"arg{i}"
        arg_names.append(name)

    # Generate argument assignments
    assignments = [
        f"call.args[{i}] = (ULONG_PTR)({name});"
        for i, name in enumerate(arg_names)
    ]

    # Format function arguments
    args_formatted = []
    for arg in args:
        if isinstance(arg['type'], dict):
            arg_type = arg['type'].get('type', 'void*')
            arg_name = arg.get('name') or arg['type'].get('name', 'unnamed')
            # Nested type structure indicates a pointer
            arg_type = f"{arg_type}*"
        else:
            arg_type = arg.get('type', 'void*')
            arg_name = arg.get('name', 'unnamed')
        args_formatted.append(f"{arg_type} {arg_name}")

    dfr_name = f"{dll.upper()}${func_name}"
    args_str = ', '.join(args_formatted) if args_formatted else 'void'
    spoofed_args = "\n    ".join(assignments) if assignments else "// No arguments"

    function_definition_stub = f'''
DECLSPEC_IMPORT {return_type} WINAPI {dfr_name}({args_str});
WINBASEAPI {return_type} WINAPI _{func_name}({args_str}) {{
    FUNCTION_CALL call = {{0}};

    call.function = (PVOID)({dfr_name});
    call.argc = {len(args_formatted)};

    {spoofed_args}

    return ({return_type})spoof_call(&call);
}}
'''
    return function_definition_stub


def validate_function_declaration(func: Dict) -> bool:
    """Validate that a function declaration has the expected structure."""
    if not isinstance(func, dict):
        return False

    if func.get("data_type") != "FuncDecl":
        return False

    func_type = func.get("type")
    if not isinstance(func_type, dict):
        return False

    if "name" not in func_type or "type" not in func_type:
        return False

    # Arguments are optional but must be a list if present
    args = func.get("arguments")
    if args is not None and not isinstance(args, list):
        return False

    return True


def load_dll_functions(dll_path: Path) -> Optional[List[Dict]]:
    """Load and parse function declarations from a DLL JSON file."""
    try:
        with open(dll_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        # Filter and validate function declarations
        functions = []
        for item in data:
            if item.get("data_type") == "FuncDecl":
                if validate_function_declaration(item):
                    functions.append(item)
                else:
                    # Log malformed entry but continue
                    func_name = item.get("name", "unknown")
                    print(f"    {colorize('[!]', Colors.YELLOW)} Skipping malformed function: {func_name}", file=sys.stderr)

        return functions

    except FileNotFoundError:
        print(f"{colorize('[!]', Colors.RED)} Error: JSON file not found: {dll_path}", file=sys.stderr)
        return None
    except json.JSONDecodeError as e:
        print(f"{colorize('[!]', Colors.RED)} Error: Invalid JSON in {dll_path}: {e}", file=sys.stderr)
        return None
    except Exception as e:
        print(f"{colorize('[!]', Colors.RED)} Error loading {dll_path}: {e}", file=sys.stderr)
        return None


def build_function_index(functions: List[Dict]) -> Dict[str, Dict]:
    """Build an index of functions by lowercase name for fast lookup."""
    index = {}
    for func in functions:
        func_type = func.get("type", {})
        func_name = func_type.get("name", "")
        if func_name:
            index[func_name.lower()] = func
    return index


def find_api_definition(api_name: str, function_index: Dict[str, Dict]) -> Optional[Dict]:
    """Find an API function definition using the pre-built index."""
    return function_index.get(api_name.lower())


def list_available_dlls(data_dir: Path) -> List[str]:
    """List all available DLL JSON files in the data directory."""
    if not data_dir.exists() or not data_dir.is_dir():
        return []

    json_files = sorted(data_dir.glob("*.json"))
    return [f.stem for f in json_files]


def get_all_dlls(data_dir: Path) -> List[str]:
    """Get all available DLL names for wildcard search."""
    return list_available_dlls(data_dir)


def generator_draugr_stubs(funcs: str, dlls: str, output_file: str, data_dir: Path) -> bool:
    """Generate Draugr stubs for specified Win32 APIs from DLL definitions."""

    # Parse and validate inputs
    win32_apis: List[str] = [api.strip() for api in funcs.split(",") if api.strip()]

    if not win32_apis:
        print(f"{colorize('[!]', Colors.RED)} Error: No APIs specified.", file=sys.stderr)
        return False

    # Handle wildcard DLL search
    if not dlls or dlls == "*":
        print(f"{colorize('[*]', Colors.BLUE)} Using wildcard: searching all available DLLs...")
        dlls_to_search = get_all_dlls(data_dir)
        if not dlls_to_search:
            print(f"{colorize('[!]', Colors.RED)} Error: No DLL JSON files found in {data_dir}", file=sys.stderr)
            return False
        print(f"{colorize('[*]', Colors.BLUE)} Found {len(dlls_to_search)} DLL definition files")
    else:
        dlls_to_search: List[str] = [dll.strip() for dll in dlls.split(",") if dll.strip()]

        if not dlls_to_search:
            print(f"{colorize('[!]', Colors.RED)} Error: No DLLs specified. Use -d flag to specify DLLs or '*' for all.", file=sys.stderr)
            return False

    # Track which APIs have been found
    found_apis: Set[str] = set()
    stubs = []
    api_sources: Dict[str, str] = {}  # Track which DLL each API came from

    print(f"{colorize('[*]', Colors.BLUE)} Searching for {len(win32_apis)} API(s) in {len(dlls_to_search)} DLL(s)...")

    for dll in dlls_to_search:
        dll_definition_path = data_dir / f"{dll.lower()}.json"

        # Skip if all APIs already found
        if len(found_apis) == len(win32_apis):
            remaining = len(dlls_to_search) - dlls_to_search.index(dll)
            print(f"{colorize('[*]', Colors.GREEN)} All APIs found! Skipping remaining {remaining} DLL(s)...")
            break

        print(f"{colorize('[*]', Colors.BLUE)} Loading {dll}.json...")
        functions = load_dll_functions(dll_definition_path)

        if functions is None:
            continue

        print(f"    Found {len(functions)} function declarations")

        # Build index for fast lookup
        function_index = build_function_index(functions)

        # Search for each requested API
        for api in win32_apis:
            if api.lower() in [found.lower() for found in found_apis]:
                continue  # Already found this API

            func_def = find_api_definition(api, function_index)
            if func_def:
                # Extract function details safely
                func_type = func_def.get("type", {})
                return_type = func_type.get("type", "void")
                args = func_def.get("arguments", [])

                # Extract actual DLL name from api_locations (first DLL in list)
                api_locations = func_def.get("api_locations", [])
                if api_locations:
                    # Get first DLL and remove .dll extension
                    actual_dll = api_locations[0].replace(".dll", "").replace(".DLL", "")
                else:
                    # Fallback to the JSON filename if no api_locations
                    actual_dll = dll

                print(f"    {colorize('[+]', Colors.GREEN)} Found {colorize(api, Colors.BOLD)} -> {return_type} ({len(args)} args) in {actual_dll}.dll")

                stub = generate_function_stub(api, actual_dll, return_type, args)
                stubs.append(stub)
                found_apis.add(api)
                api_sources[api] = actual_dll

    # Report results
    missing_apis = [api for api in win32_apis if api.lower() not in [found.lower() for found in found_apis]]

    print()  # Blank line for readability

    if missing_apis:
        print(f"{colorize('[!]', Colors.YELLOW)} Warning: {len(missing_apis)} API(s) not found:")
        for api in missing_apis:
            print(f"    - {api}")
        print()

    if not stubs:
        print(f"{colorize('[!]', Colors.RED)} Error: No stubs generated. No APIs found.", file=sys.stderr)
        return False

    # Write stubs to file
    try:
        output_path = Path(output_file)
        with open(output_path, "w") as f:
            # Add header comment
            f.write("// Generated by draugrgen - Draugr stub generator\n")
            f.write(f"// Total stubs: {len(stubs)}\n")
            f.write("// API -> DLL mapping:\n")
            for api in sorted(found_apis):
                f.write(f"//   {api} -> {api_sources.get(api, 'unknown')}.dll\n")
            f.write("\n")

            # Write stubs
            f.write("\n".join(stubs))

        print(f"{colorize('[+]', Colors.GREEN)} Successfully generated {len(stubs)} stub(s) -> {output_path}")
        print(f"{colorize('[*]', Colors.BLUE)} Coverage: {len(found_apis)}/{len(win32_apis)} APIs ({len(found_apis)*100//len(win32_apis)}%)")
        return True

    except IOError as e:
        print(f"{colorize('[!]', Colors.RED)} Error writing {output_file}: {e}", file=sys.stderr)
        return False


def main():
    parser = argparse.ArgumentParser(
        description="Win32 API parser + Draugr stub generator for call stack spoofing research",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Search specific DLLs for APIs
  %(prog)s -f WinHttpOpen,WinHttpConnect -d WinHttp

  # Search all DLLs (wildcard)
  %(prog)s -f CreateFileA,ReadFile,WriteFile -d "*"

  # Custom output file
  %(prog)s -f VirtualAlloc -d Kernel32 -o my_stubs.c

  # List available DLL definitions
  %(prog)s --list-dlls
        """
    )

    parser.add_argument(
        "-f", "--funcs",
        type=str,
        help="Comma-separated list of Win32 APIs to parse (e.g., WinHttpOpen,CreateFileA)"
    )
    parser.add_argument(
        "-d", "--dlls",
        type=str,
        help="Comma-separated list of DLLs to search (e.g., WinHttp,Kernel32) or '*' for all"
    )
    parser.add_argument(
        "-o", "--output",
        type=str,
        default="stubs.txt",
        help="Output file path (default: stubs.txt)"
    )
    parser.add_argument(
        "--list-dlls",
        action="store_true",
        help="List all available DLL definition files and exit"
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path("windows_sdk_data/data"),
        help="Path to directory containing DLL JSON files (default: windows_sdk_data/data)"
    )

    args = parser.parse_args()

    # Handle --list-dlls
    if args.list_dlls:
        data_dir = args.data_dir
        if not data_dir.exists():
            print(f"{colorize('[!]', Colors.RED)} Error: Data directory not found: {data_dir}", file=sys.stderr)
            sys.exit(1)

        dlls = list_available_dlls(data_dir)
        if not dlls:
            print(f"{colorize('[!]', Colors.YELLOW)} No DLL definition files found in {data_dir}")
            sys.exit(0)

        print(f"{colorize('[*]', Colors.BLUE)} Available DLL definitions ({len(dlls)}):\n")

        # Print in columns for better readability
        col_width = max(len(dll) for dll in dlls) + 2
        cols = 3
        for i in range(0, len(dlls), cols):
            row = dlls[i:i+cols]
            print("  " + "".join(dll.ljust(col_width) for dll in row))

        sys.exit(0)

    # Validate required arguments for stub generation
    if not args.funcs:
        parser.error("the following arguments are required: -f/--funcs")

    if not args.dlls:
        parser.error("the following arguments are required: -d/--dlls")

    # Validate data directory exists
    if not args.data_dir.exists():
        print(f"{colorize('[!]', Colors.RED)} Error: Data directory not found: {args.data_dir}", file=sys.stderr)
        print(f"{colorize('[*]', Colors.BLUE)} Tip: Make sure you cloned with --recurse-submodules", file=sys.stderr)
        sys.exit(1)

    success = generator_draugr_stubs(args.funcs, args.dlls, args.output, args.data_dir)
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
