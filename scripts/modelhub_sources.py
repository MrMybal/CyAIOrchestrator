"""Locate and fingerprint the CyModelHub client sources without modifying that checkout."""
import hashlib,json,shutil,subprocess
from pathlib import Path
FALLBACK_REVISION='bda477b76f563fef6b02213fe630a87530399c9f'
CLIENT_FILES=['CMakeLists.txt','include/cymodelhub/client.hpp','src/client.cpp','src/platform.cpp','src/platform.hpp','third_party/nlohmann/json.hpp','third_party/nlohmann/LICENSE.MIT','LICENSE-MIT']

def sources(directory,build):
    source=Path(directory).resolve()
    if not source.is_dir():
        source=build/'modelhub-source'
        if not source.exists():subprocess.run(['git','clone','https://github.com/MrMybal/CyModelHub',str(source)],check=True)
        subprocess.run(['git','-c','safe.directory='+source.as_posix(),'-C',str(source),'checkout','--detach',FALLBACK_REVISION],check=True)
    def git(*args):return subprocess.check_output(['git','-c','safe.directory='+source.as_posix(),'-C',str(source),*args],text=True).strip()
    fingerprints={name:hashlib.sha256((source/name).read_bytes()).hexdigest() for name in CLIENT_FILES}
    dirty=git('diff','HEAD','--name-only','--',*CLIENT_FILES).splitlines()
    version=__import__('re').search(r'project\(CyModelHub VERSION ([0-9.]+)',(source/'CMakeLists.txt').read_text('utf-8'))[1]
    return source,{'version':version,'revision':git('rev-parse','HEAD'),'source':'https://github.com/MrMybal/CyModelHub','client_sources_modified':dirty,'client_sources_sha256':fingerprints,'component':'CyModelHub::Client','license':'MIT'}

def unchanged(source,metadata):
    if any(hashlib.sha256((source/name).read_bytes()).hexdigest()!=digest for name,digest in metadata['client_sources_sha256'].items()):
        raise ValueError('CyModelHub client sources changed during compilation; rebuild to record their actual revision')

def stage_notices(source,runtime,metadata):
    unchanged(source,metadata)
    shutil.copy2(source/'LICENSE-MIT',runtime/'CyModelHub-Client-LICENSE.txt')
    shutil.copy2(source/'third_party/nlohmann/LICENSE.MIT',runtime/'CyModelHub-json-LICENSE.txt')
    (runtime/'modelhub-build.json').write_text(json.dumps(metadata,indent=2)+'\n',encoding='utf-8')