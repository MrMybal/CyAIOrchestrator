"""Build the pinned CyMCPSDK and the CyAI host adapter locally (no Actions)."""
import argparse,json,os,shutil,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
REVISION='721df76c33e49d7d7b05bb55dc388e2b2207184b'

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,default=Path('D:/_Project/CyMCPSDK'))
    parser.add_argument('--modelhub-source',type=Path,default=Path('D:/_Project/CyModelHub'))
    parser.add_argument('--curl-root',type=Path)
    parser.add_argument('--cmake',default=shutil.which('cmake'))
    parser.add_argument('--test',action='store_true')
    parser.add_argument('--code-mode',action=argparse.BooleanOptionalAction,default=True)
    parser.add_argument('--insight',action=argparse.BooleanOptionalAction,default=False)
    parser.add_argument('--quickjs-source',type=Path)
    parser.add_argument('--insight-source',type=Path)
    parser.add_argument('--preserve-modelhub-runtime',type=Path,help='Reuse an already built client without touching the independent CyModelHub checkout')
    parser.add_argument('--runtime-dir',type=Path,help='Stage an alternate runtime for local acceptance tests')
    args=parser.parse_args()
    build=ROOT/'build-native-sdk';build.mkdir(exist_ok=True)
    from modelhub_sources import sources,stage_notices
    if args.preserve_modelhub_runtime:
        preserved=args.preserve_modelhub_runtime.resolve()
        modelhub_metadata=json.loads((preserved/'modelhub-build.json').read_text('utf-8'))
        modelhub_source=None
        if not (preserved/('cyai_modelhub.dll' if os.name=='nt' else 'libcyai_modelhub.so')).is_file():
            raise ValueError('The preserved CyModelHub client runtime is incomplete')
    else:modelhub_source,modelhub_metadata=sources(args.modelhub_source,build)
    source=args.source.resolve()
    if not source.is_dir():
        source=build/'sdk-source'
        if not source.exists():subprocess.run(['git','clone','https://github.com/MrMybal/CyMCPSDK',str(source)],check=True)
        subprocess.run(['git','-c','safe.directory='+source.as_posix(),'-C',str(source),'checkout','--detach',REVISION],check=True)
    def git(*flags):return subprocess.check_output(['git','-c','safe.directory='+source.as_posix(),'-C',str(source),*flags],text=True).strip()
    if git('rev-parse','HEAD')!=REVISION or git('status','--porcelain','--untracked-files=no'):
        raise ValueError('SDK sources must be clean at the pinned discovery revision '+REVISION)
    if 'project(CyMCPSDK VERSION 0.8.0 ' not in (source/'CMakeLists.txt').read_text('utf-8'):
        raise ValueError('Expected SDK 0.8.0 sources')
    cmake=args.cmake
    if not cmake and os.name=='nt':
        cmake=str(Path(os.environ.get('ProgramFiles','C:/Program Files'))/'Microsoft Visual Studio/2022/Community/Common7/IDE/CommonExtensions/Microsoft/CMake/CMake/bin/cmake.exe')
    if not cmake or not Path(cmake).is_file():raise ValueError('CMake 3.24+ is required')
    configure=[cmake,'-S',str(ROOT/'native'),'-B',str(build/'build'),'-DCYMCP_SOURCE_DIR='+source.as_posix(),'-DCYAI_SDK_REVISION='+REVISION,'-DCYMODELHUB_SOURCE_DIR='+(modelhub_source.as_posix() if modelhub_source else '')]
    configure+=['-DCYMCP_BUILD_CODE_MODE='+('ON' if args.code_mode else 'OFF'),
                '-DCYMCP_ENABLE_INSIGHT='+('ON' if args.insight else 'OFF')]
    quickjs=args.quickjs_source
    cached=source/'.cache/quickjs-ng/quickjs-ng-quickjs-d7215b0'
    if quickjs is None and cached.is_dir():quickjs=cached
    if args.code_mode and quickjs:configure+=['-DCYMCP_QUICKJS_SOURCE_DIR='+quickjs.resolve().as_posix()]
    if args.insight_source:configure+=['-DFETCHCONTENT_SOURCE_DIR_CYINSIGHTLIB='+args.insight_source.resolve().as_posix(),'-DCYMCP_INSIGHT_FETCH=OFF']
    else:configure+=['-DFETCHCONTENT_SOURCE_DIR_CYINSIGHTLIB=','-DCYMCP_INSIGHT_FETCH=ON']
    if os.name=='nt':configure+=['-G','Visual Studio 17 2022','-A','x64']
    curl=args.curl_root or source/'.tools/curl/windows-x64'
    if curl.is_dir():configure+=['-DCURL_ROOT='+curl.as_posix()]
    subprocess.run(configure,check=True)
    subprocess.run([cmake,'--build',str(build/'build'),'--config','Release','--parallel','4'],check=True)
    runtime=args.runtime_dir or build/'runtime';runtime.mkdir(parents=True,exist_ok=True)
    binary=build/'build'/('Release/cyai_mcp.dll' if os.name=='nt' else 'libcyai_mcp.so')
    shutil.copy2(binary,runtime/binary.name)
    modelhub_name='cyai_modelhub.dll' if os.name=='nt' else 'libcyai_modelhub.so'
    modelhub_binary=(preserved/modelhub_name if modelhub_source is None else build/'build'/('Release/cyai_modelhub.dll' if os.name=='nt' else modelhub_name))
    if modelhub_binary.resolve()!=(runtime/modelhub_name).resolve():shutil.copy2(modelhub_binary,runtime/modelhub_name)
    if args.insight:
        runtime_name='CyInsightLib.dll' if os.name=='nt' else 'libCyInsightLib.so'
        dependency=next((build/'build').rglob(runtime_name),None)
        if dependency is None:raise ValueError('Shared CyInsightLib runtime was not built')
        shutil.copy2(dependency,runtime/runtime_name)
        shutil.copy2(source/'third_party/cyinsightlib/LICENSE',runtime/'CyInsightLib-MIT.txt')
    else:
        for name in ['CyInsightLib.dll','libCyInsightLib.so','CyInsightLib-MIT.txt']:
            (runtime/name).unlink(missing_ok=True)
    if args.code_mode:
        qjs=quickjs or build/'build/_deps/cymcp_quickjs-src'
        shutil.copy2(qjs/'LICENSE',runtime/'QuickJS-NG-MIT.txt')
    else:(runtime/'QuickJS-NG-MIT.txt').unlink(missing_ok=True)
    if modelhub_source:stage_notices(modelhub_source,runtime,modelhub_metadata)
    else:
        for name in ['modelhub-build.json','CyModelHub-Client-LICENSE.txt','CyModelHub-json-LICENSE.txt']:
            if (preserved/name).resolve()!=(runtime/name).resolve():shutil.copy2(preserved/name,runtime/name)
    for name in ['LICENSE','THIRD_PARTY_NOTICES.md']:shutil.copy2(source/name,runtime/('CyMCPSDK-'+name))
    notices={'third_party/nlohmann/LICENSE.MIT':'nlohmann-json-LICENSE.txt','third_party/httplib/LICENSE':'cpp-httplib-LICENSE.txt','third_party/picosha2/LICENSE':'PicoSHA2-LICENSE.txt','third_party/curl/COPYING':'curl-COPYING.txt'}
    for source_name,target_name in notices.items():shutil.copy2(source/source_name,runtime/target_name)
    metadata={'version':'0.8.0','revision':REVISION,'source':'https://github.com/MrMybal/CyMCPSDK','modules':['Core','Platform','Http','MCP','AI','Local']+(['CodeMode'] if args.code_mode else []),'code_mode':args.code_mode,'insight':args.insight,'insight_revision':'bc844721f2c1be0d037cc506be4f7d0d921329a4' if args.insight else None,'quickjs_revision':'d7215b0ad3fc2c562e8317fd9bca058fd4863804' if args.code_mode else None}
    (runtime/'sdk-build.json').write_text(json.dumps(metadata,indent=2)+'\n',encoding='utf-8')
    if args.test:
        ctest=Path(cmake).with_name('ctest.exe' if os.name=='nt' else 'ctest')
        subprocess.run([str(ctest),'--test-dir',str(build/'build/sdk'),'-C','Release','--parallel','4','--output-on-failure'],check=True)
    print(json.dumps({'sdk':metadata,'modelhub_client':modelhub_metadata},indent=2))

if __name__=='__main__':main()