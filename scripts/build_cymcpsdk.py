"""Build the pinned CyMCPSDK and the CyAI host adapter locally (no Actions)."""
import argparse,json,os,shutil,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
REVISION='35d2d4fd85982d3d0ba278594e85fa37f325b4f2'

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,default=Path('D:/_Project/CyMCPSDK'))
    parser.add_argument('--modelhub-source',type=Path,default=Path('D:/_Project/CyModelHub'))
    parser.add_argument('--curl-root',type=Path)
    parser.add_argument('--cmake',default=shutil.which('cmake'))
    parser.add_argument('--test',action='store_true')
    args=parser.parse_args()
    build=ROOT/'build-native-sdk';build.mkdir(exist_ok=True)
    from modelhub_sources import sources,stage_notices
    modelhub_source,modelhub_metadata=sources(args.modelhub_source,build)
    source=args.source.resolve()
    if not source.is_dir():
        source=build/'sdk-source'
        if not source.exists():subprocess.run(['git','clone','https://github.com/MrMybal/CyMCPSDK',str(source)],check=True)
        subprocess.run(['git','-c','safe.directory='+source.as_posix(),'-C',str(source),'checkout','--detach',REVISION],check=True)
    def git(*flags):return subprocess.check_output(['git','-c','safe.directory='+source.as_posix(),'-C',str(source),*flags],text=True).strip()
    if git('rev-parse','HEAD')!=REVISION or git('status','--porcelain','--untracked-files=no'):
        raise ValueError('SDK sources must be clean at the pinned discovery revision '+REVISION)
    if 'project(CyMCPSDK VERSION 0.7.5 ' not in (source/'CMakeLists.txt').read_text('utf-8'):
        raise ValueError('Expected SDK 0.7.5 sources')
    cmake=args.cmake
    if not cmake and os.name=='nt':
        cmake=str(Path(os.environ.get('ProgramFiles','C:/Program Files'))/'Microsoft Visual Studio/2022/Community/Common7/IDE/CommonExtensions/Microsoft/CMake/CMake/bin/cmake.exe')
    if not cmake or not Path(cmake).is_file():raise ValueError('CMake 3.24+ is required')
    configure=[cmake,'-S',str(ROOT/'native'),'-B',str(build/'build'),'-DCYMCP_SOURCE_DIR='+source.as_posix(),'-DCYAI_SDK_REVISION='+REVISION,'-DCYMODELHUB_SOURCE_DIR='+modelhub_source.as_posix()]
    if os.name=='nt':configure+=['-G','Visual Studio 17 2022','-A','x64']
    curl=args.curl_root or source/'.tools/curl/windows-x64'
    if curl.is_dir():configure+=['-DCURL_ROOT='+curl.as_posix()]
    subprocess.run(configure,check=True)
    subprocess.run([cmake,'--build',str(build/'build'),'--config','Release','--parallel','4'],check=True)
    runtime=build/'runtime';runtime.mkdir(exist_ok=True)
    binary=build/'build'/('Release/cyai_mcp.dll' if os.name=='nt' else 'libcyai_mcp.so')
    shutil.copy2(binary,runtime/binary.name)
    modelhub_binary=build/'build'/('Release/cyai_modelhub.dll' if os.name=='nt' else 'libcyai_modelhub.so')
    shutil.copy2(modelhub_binary,runtime/modelhub_binary.name)
    stage_notices(modelhub_source,runtime,modelhub_metadata)
    for name in ['LICENSE','THIRD_PARTY_NOTICES.md']:shutil.copy2(source/name,runtime/('CyMCPSDK-'+name))
    notices={'third_party/nlohmann/LICENSE.MIT':'nlohmann-json-LICENSE.txt','third_party/httplib/LICENSE':'cpp-httplib-LICENSE.txt','third_party/picosha2/LICENSE':'PicoSHA2-LICENSE.txt','third_party/curl/COPYING':'curl-COPYING.txt'}
    for source_name,target_name in notices.items():shutil.copy2(source/source_name,runtime/target_name)
    metadata={'version':'0.7.5','revision':REVISION,'source':'https://github.com/MrMybal/CyMCPSDK','modules':['Core','Platform','Http','MCP','AI','Local']}
    (runtime/'sdk-build.json').write_text(json.dumps(metadata,indent=2)+'\n',encoding='utf-8')
    if args.test:
        ctest=Path(cmake).with_name('ctest.exe' if os.name=='nt' else 'ctest')
        subprocess.run([str(ctest),'--test-dir',str(build/'build/sdk'),'-C','Release','--output-on-failure'],check=True)
    print(json.dumps({'sdk':metadata,'modelhub_client':modelhub_metadata},indent=2))

if __name__=='__main__':main()