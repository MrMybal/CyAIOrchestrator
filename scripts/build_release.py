"""Build a signed CyInstaller release locally; never invokes a GitHub workflow."""
import argparse,json,os,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from cyai import __version__
from build_documentation import verify_export
from package_policy import validate_payload

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage',type=Path,default=ROOT/'dist-next/CyAIOrchestrator')
    parser.add_argument('--engine-dir',type=Path,default=Path('D:/_Project/CyInstaller/build/bin/Release'))
    parser.add_argument('--key',type=Path,default=Path(os.environ.get('LOCALAPPDATA',Path.home()))/'CyInstallerSigning/CyAIOrchestrator/publisher.key')
    parser.add_argument('--previous',type=Path)
    parser.add_argument('--output',type=Path,default=ROOT/'releases'/('v'+__version__))
    args=parser.parse_args()
    stage=args.stage.resolve();engine=args.engine_dir.resolve()/'cyinstall.exe'
    if not (stage/'CyAIOrchestrator.exe').is_file():raise ValueError('Build the desktop application first')
    if not (stage/'CyAI-CLI.exe').is_file():raise ValueError('The console SDK/MCP CLI must be included in the application payload')
    if (stage/'_cyinstall').exists():raise ValueError('The payload must not contain fabricated CyInstaller metadata')
    validate_payload(p.relative_to(stage).as_posix() for p in stage.rglob('*') if p.is_file())
    if any(p.suffix.lower() in {'.key','.pdb','.pfx'} for p in stage.rglob('*') if p.is_file()):raise ValueError('Signing keys and debug symbols are not application payload')
    verify_export(ROOT);verify_export(ROOT,stage/'_internal/Documentation',check_inputs=False)
    sdk=json.loads((stage/'_internal/cyai/native/sdk-build.json').read_text('utf-8'))
    pinned=json.loads((ROOT/'native/sdk-source.json').read_text('utf-8'))
    if sdk['revision']!=pinned['revision'] or sdk['version']!=pinned['version']:raise ValueError('Rebuild the pinned SDK adapter before packaging')
    if not engine.is_file() or not engine.with_name('cyinstall-ui.exe').is_file():raise ValueError('A matching CyInstaller CLI and UI are required')
    if not args.key.is_file():raise ValueError('Provide the existing publisher signing key with --key; never commit private keys')
    if args.key.resolve().is_relative_to(ROOT):raise ValueError('The publisher signing key must remain outside the application repository')
    manifest=ROOT/'.cyinstaller/cyinstaller.json'
    subprocess.run([str(engine),'--json','manifest','validate',str(manifest)],check=True)
    command=[str(engine),'--json','release','--manifest',str(manifest),'--changelog',str(ROOT/'CHANGELOG.md'),'--app-dir',str(stage),'--version',__version__,'--out',str(args.output.resolve()),'--key',str(args.key.resolve())]
    if args.previous:command+=['--previous',str(args.previous.resolve())]
    subprocess.run(command,check=True)
    print('Signed CyInstaller release:',args.output.resolve())

if __name__=='__main__':main()