# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
import sys
from PyInstaller.utils.hooks import collect_data_files, collect_all

root = Path(SPECPATH).resolve().parent
sys.path.insert(0, str(root / 'scripts'))
from package_policy import payload_problem
from build_documentation import verify_export
verify_export(root)

# The Python SDK is small. Its native CLI is a user-installed optional component.
sdk_data, sdk_binaries, sdk_imports = collect_all('claude_agent_sdk')
data = collect_data_files('cyai') + sdk_data
data += [(str(root / 'Documentation'), 'Documentation')]
data += [(str(root / '.cyinstaller/notices'), 'licenses/CyInstaller')]
data += [(str(root / 'LICENSE'), '.'), (str(root / 'README.md'), '.')]
data = [(source, target) for source, target in data if not payload_problem(target + '/' + Path(source).name)]
native_runtime = root / 'build-native-sdk/runtime'
native_clients = ['cyai_mcp.dll', 'cyai_modelhub.dll']
import json
native_metadata=json.loads((native_runtime/'sdk-build.json').read_text('utf-8'))
if native_metadata.get('insight'):native_clients+=['CyInsightLib.dll']
if any(not (native_runtime / name).is_file() for name in native_clients):raise ValueError('Build the native clients with scripts/build_cymcpsdk.py before packaging')
# A pre-migration binary can report the same version but lacks the AI ABI.
import ctypes
if not ctypes.CDLL(str(native_runtime/'cyai_mcp.dll')).cyai_sdk_features() & 8:
    raise ValueError('Rebuild cyai_mcp with CyMCP::AI before packaging')
data += [(str(p), 'cyai/native') for p in native_runtime.iterdir() if p.suffix != '.dll' and p.is_file()]
binaries = [(str(native_runtime / name), 'cyai/native') for name in native_clients] + [(source, target) for source, target in sdk_binaries if not payload_problem(target + '/' + Path(source).name)]

a = Analysis([str(root / 'scripts' / 'desktop_entry.py')], pathex=[str(root)],
    binaries=binaries, datas=data, hiddenimports=sdk_imports, hookspath=[], hooksconfig={}, runtime_hooks=[],
    excludes=['torch', 'tensorflow', 'transformers', 'onnxruntime'], noarchive=False, optimize=0)
# Apply the same rule after hooks have contributed additional files.
a.datas = [row for row in a.datas if not payload_problem(row[0])]
a.binaries = [row for row in a.binaries if not payload_problem(row[0])]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='CyAIOrchestrator', debug=False,
    bootloader_ignore_signals=False, strip=False, upx=True, console=False,
    disable_windowed_traceback=False, argv_emulation=False, target_arch=None,
    codesign_identity=None, entitlements_file=None, icon=str(root / 'cyai/web/cyai-logo.ico'))
cli = EXE(pyz, a.scripts, [], exclude_binaries=True, name='CyAI-CLI', debug=False,
    bootloader_ignore_signals=False, strip=False, upx=True, console=True,
    icon=str(root / 'cyai/web/cyai-logo.ico'))
coll = COLLECT(exe, cli, a.binaries, a.datas, strip=False, upx=True, upx_exclude=[], name='CyAIOrchestrator')
