"""Bind the fresh public Git fetch to the corrected independent build and full RC38 acceptance."""
from pathlib import Path
from hashlib import sha256,sha1
import argparse,json,os,re,shutil,stat,subprocess,sys,tempfile

def require(condition,message):
 if not condition:raise ValueError(message)
def ordinary(path,directory=False):
 path=Path(path).absolute()
 require(not path.is_symlink() and not any(parent.is_symlink() for parent in path.parents),'Linked reproduction input')
 require(path.is_dir() if directory else path.is_file() and stat.S_ISREG(path.stat().st_mode),'Expected ordinary reproduction input')
 return path.resolve()
def digest(path):return sha256(ordinary(path).read_bytes()).hexdigest()
ENV=dict(os.environ,GIT_OPTIONAL_LOCKS='0',GIT_NO_REPLACE_OBJECTS='1')
for _name in ('GIT_DIR','GIT_WORK_TREE','GIT_INDEX_FILE','GIT_ALTERNATE_OBJECT_DIRECTORIES'):ENV.pop(_name,None)
def git(repository,*args):return subprocess.check_output(['git','-C',str(repository),*args],env=ENV)
def saved(path):
 path=ordinary(path)
 return json.loads(path.read_text())
def git_inventory(repository,commit):
 tree=git(repository,'ls-tree','-rz',commit);entries={}
 for raw in tree.split(b'\0'):
  if not raw:continue
  metadata,name=raw.split(b'\t',1);mode,kind,blob=metadata.decode().split()
  require(kind=='blob' and mode in ('100644','100755'),'Unsupported public Git entry')
  entries[name.decode()]={'mode':mode,'gitBlob':blob}
 blobs=sorted({row['gitBlob'] for row in entries.values()})
 data=git_batch(repository,blobs);offset=0;hashes={}
 for blob in blobs:
  end=data.index(b'\n',offset);identity,kind,size=data[offset:end].decode().split();length=int(size)
  require(identity==blob and kind=='blob','Fetched Git object differs')
  body=data[end+1:end+1+length];require(len(body)==length and data[end+1+length:end+2+length]==b'\n','Truncated Git object')
  require(sha1(b'blob '+str(length).encode()+b'\0'+body).hexdigest()==blob,'Fetched Git blob bytes do not match its identity')
  hashes[blob]={'bytes':length,'sha256':sha256(body).hexdigest()};offset=end+2+length
 require(offset==len(data),'Unexpected Git object output')
 for row in entries.values():row.update(hashes[row['gitBlob']])
 return tree,entries
def git_batch(repository,blobs):
 return subprocess.check_output(['git','-C',str(repository),'cat-file','--batch'],input=('\n'.join(blobs)+'\n').encode(),env=ENV)
def distribution(root):
 rows={}
 for path in sorted((root/'dist').rglob('*')):
  require(not path.is_symlink(),'Linked distribution entry')
  if path.is_file():rows[path.relative_to(root/'dist').as_posix()]={'bytes':path.stat().st_size,'sha256':digest(path)}
 return rows

def main():
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--source',required=True,type=Path);parser.add_argument('--public-repository',required=True,type=Path)
 parser.add_argument('--source-check',required=True,type=Path);parser.add_argument('--acceptance',required=True,type=Path)
 parser.add_argument('--source-check-sha256',required=True)
 parser.add_argument('--public-commit',required=True)
 parser.add_argument('--fetch-commands',required=True,type=Path)
 parser.add_argument('--output-directory',required=True,type=Path)
 args=parser.parse_args();root=ordinary(args.source,True);public=ordinary(args.public_repository,True);output=args.output_directory.absolute()
 require(not output.exists() and not output.is_symlink(),'Choose a new reproduction output directory')
 output=ordinary(output.parent,True)/output.name
 require(not output.is_relative_to(root) and not output.is_relative_to(public),'Reproduction output must be outside both source repositories')
 CHECK_SHA=args.source_check_sha256;PUBLIC_COMMIT=args.public_commit
 require(re.fullmatch('[0-9a-f]{64}',CHECK_SHA) and re.fullmatch('[0-9a-f]{40}',PUBLIC_COMMIT),'Expected exact independently reviewed identities')
 require(digest(args.source_check)==CHECK_SHA,'Independent source-check receipt differs from the independently recorded bytes')
 check=saved(args.source_check)
 require(check.get('passed') is True and check.get('trackedGitClean') is True and check.get('version')=='0.1.0-rc.38','Independent RC38 source checks must pass')
 LOCAL_COMMIT=check['sourceCommit'];SOURCE_TREE=check['sourceTree']
 require(re.fullmatch('[0-9a-f]{40}',LOCAL_COMMIT) and re.fullmatch('[0-9a-f]{40}',SOURCE_TREE),'Independent source identity is malformed')
 fetch=saved(args.fetch_commands);fetch_sha=digest(args.fetch_commands)
 require(len(fetch)==2 and all(row.get('exitCode')==0 for row in fetch),'Fresh Git fetch did not finish')
 require(fetch[0]['command']==['git','init','--bare',str(public)]
         and fetch[1]['command']==['git','-C',str(public),'fetch','--depth=2',
                                  'https://github.com/surimono-app/zugumi.git',PUBLIC_COMMIT],
         'Fresh Git fetch does not identify the expected public repository and commit')
 require(git(public,'rev-parse','FETCH_HEAD').decode().strip()==PUBLIC_COMMIT,'Fresh fetched commit differs')
 require(git(public,'cat-file','-t',PUBLIC_COMMIT).decode().strip()=='commit'
         and git(root,'cat-file','-t',LOCAL_COMMIT).decode().strip()=='commit','Source identity must name commit objects')
 require(git(public,'rev-parse',PUBLIC_COMMIT+'^{tree}').decode().strip()==SOURCE_TREE,'Public source tree differs')
 require(git(root,'rev-parse',LOCAL_COMMIT+'^{tree}').decode().strip()==SOURCE_TREE,'Local accepted source tree differs')
 tree,public_files=git_inventory(public,PUBLIC_COMMIT)
 require(tree==git(root,'ls-tree','-rz',LOCAL_COMMIT) and len(public_files)==check['python']['sourceFiles'],'Fresh public source inventory differs')
 build_path=Path(check['build']['file']);require(digest(build_path)==check['build']['sha256'],'Independent build receipt differs')
 build=saved(build_path)
 require(build.get('passed') is True and build['head']==LOCAL_COMMIT and build['tree']==SOURCE_TREE
         and build['exactDistribution'] is True and build['referenceUnchanged'] is True
         and build['trackedBefore']==build['trackedAfter']=='','Independent build is incomplete')
 steps=build.get('steps',[])
 require(len(steps)==3 and {step['name'] for step in steps}=={'check','build','bundle-audit'},'The three independent build commands are required')
 for step in steps:
  require(step.get('exitCode')==0 and digest(step['log'])==step.get('logSHA256'),'An independent command log differs')
 check_log=ordinary(next(step['log'] for step in steps if step['name']=='check')).read_text()
 counts=[re.findall(pattern,check_log) for pattern in (r'\n\s+(\d+) pass\n',r'\n\s+(\d+) fail\n',r'\n\s+(\d+) expect\(\) calls\n')]
 require(counts==[[str(check['build']['unitTests'])],['0'],[str(check['build']['unitAssertions'])]],'Independent Bun totals differ from their exact log')
 built=distribution(Path(build['source']));current=distribution(root)
 require(built==current==build['distribution'] and len(current)==build['fileCount']==check['build']['distributionFileCount'],'The independent or current distribution differs')
 modes=lambda base:{name:'100755' if (base/'dist'/name).stat().st_mode&0o111 else '100644' for name in current}
 require(modes(root)==modes(Path(build['source']))==build.get('distributionModes'),'Rebuilt distribution executable modes differ')
 CORE=current['zugumi.js']['sha256'];declarations=sum(name.endswith('.d.ts') for name in current)
 require(declarations==build['declarationCount']==check['build']['declarationCount'],'Current declaration inventory differs')
 python_path=Path(check['python']['file']);require(digest(python_path)==check['python']['sha256'],'Python gate receipt differs')
 python=saved(python_path)
 sys.dont_write_bytecode=True;sys.path.insert(0,str(root/'scripts'))
 from check_python_source import selection_entries,exact_partition
 selection=saved(root/'scripts/python-source-selection.json')
 selected,excluded=selection_entries(selection,root)
 exact_partition(python.get('discoveredTestIds',[]),selected,excluded)
 require(python.get('version')=='0.1.0-rc.38' and python.get('passed') is True and python['sourceCommit']==LOCAL_COMMIT and python['sourceTreeSHA']==SOURCE_TREE
         and python['sourceAndDistributionUnchanged'] is True and python['testsRun']==python['successfulTests']==python['selectedTests']
         and python['selectedTests']==len(selected) and python['discoveredTests']==len(selected)+len(excluded)
         and python['excludedHistoricalTests']==excluded
         and python['selectedTestIds']==python['executedTestIds']==selected,'Python gate source or execution differs')
 for field,name in (('selectionSHA256','python-source-selection.json'),('exclusionsSHA256','python-source-exclusions.json'),('runnerSHA256','check_python_source.py')):
  require(python.get(field)==digest(root/'scripts'/name),'Current Python producer or selection differs')
 require(python.get('untrackedEvidenceFiles')==[] and python.get('originalFullHistoryRecovered') is False
         and python.get('completeHistoricalSuitePassed') is False,'Python historical or immutable-source scope differs')
 for name in ('failures','errors','skipped','expectedFailures','unexpectedSuccesses','selectionMissingFromDiscovery','discoveryMissingFromSelection'):
  require(python.get(name)==[],'Python gate is incomplete: '+name)
 python_artifacts={}
 require(set(python.get('artifacts',{}))=={'log','inventory'},'Both Python supporting artifacts are required')
 for label,artifact in python['artifacts'].items():
  path=python_path.parent/artifact['file'];require(digest(path)==artifact['sha256'] and path.stat().st_size==artifact['bytes'],'Python gate artifact differs')
  require(path.name==artifact['file'],'Python gate supporting artifact must be directly adjacent')
  python_artifacts[label]=path
 python_inventory=saved(python_artifacts['inventory'])
 require(python_inventory.get('trackedSource')==public_files
         and python_inventory.get('distribution')=={'dist/'+name:row for name,row in current.items()}
         and python_inventory.get('untrackedEvidenceFiles')==[],'Python inventory differs from the fresh public Git tree or rebuilt distribution')
 sys.path.insert(0,str(root/'scripts'))
 import reproduce_rc38 as release
 from verify_frozen_acceptance import verify_acceptance,local_inputs
 receipt=verify_acceptance(args.acceptance,root,release=release)
 require(receipt['sourceCommit']==LOCAL_COMMIT and receipt['coreSHA256']==CORE and len(receipt['steps'])==60,'Complete acceptance identity differs')
 bindings={}
 for key,path in local_inputs(root,release=release).items():
  name=path.relative_to(root).as_posix();checksum=receipt['inputSHA256'][key]
  if name in public_files:
   require(public_files[name]['sha256']==checksum,'Frozen public source input differs: '+key)
   bindings[key]={'kind':'fresh-public-Git-file','file':name,'sha256':checksum,'gitBlob':public_files[name]['gitBlob']}
  elif name.startswith('dist/'):
   require(current[name[5:]]['sha256']==checksum,'Frozen rebuilt distribution differs: '+key)
   bindings[key]={'kind':'independent-build-from-identical-source','file':name,'sha256':checksum}
  else:raise ValueError('Unmapped frozen local input: '+key)
 for engine in release.ENGINES:
  key='catalogueBaseline-'+engine;name=release.CATALOGUE_PATH+'/development-'+engine+'.json'
  require(public_files[name]['sha256']==receipt['inputSHA256'][key],'Public RC37 catalogue baseline differs')
  bindings[key]={'kind':'fresh-public-Git-file','file':name,'sha256':receipt['inputSHA256'][key],'gitBlob':public_files[name]['gitBlob']}
 external=set(receipt['inputSHA256'])-set(bindings)
 require(external=={'runtimeArchive'}|{key for key in receipt['inputSHA256'] if key.startswith('baseline-')},'Unmapped accepted input identity')
 for key in external:bindings[key]={'kind':'complete-acceptance-external-artifact','sha256':receipt['inputSHA256'][key]}
 acceptance_sha=digest(args.acceptance/'acceptance.json')
 output.parent.mkdir(parents=True,exist_ok=True)
 staging=Path(tempfile.mkdtemp(prefix='.'+output.name+'-pending-',dir=output.parent))
 support=staging/'public-source-reproduction';support.mkdir()
 copied={}
 def retain(path,name):
  path=Path(path);target=support/name;expected=digest(path)
  require(not target.exists(),'Duplicate reproduction artifact')
  shutil.copyfile(path,target);require(digest(target)==expected,'Reproduction copy differs')
  copied[path]=expected
  return {'file':target.relative_to(staging).as_posix(),'sha256':expected,'bytes':target.stat().st_size}
 try:
  source_check_record=retain(args.source_check,'independent-source-check.json')
  build_record=retain(build_path,'independent-build.json')
  python_record=retain(python_path,'python-source-gate.json')
  python_support={label:retain(path,path.name) for label,path in python_artifacts.items()}
  fetch_record=retain(args.fetch_commands,'fetch-commands.json')
  producer_record=retain(Path(__file__),'prepare_public_source_reproduction.py')
  inventory_path=support/'public-git-files.json'
  inventory_path.write_text(json.dumps({'sourceCommit':PUBLIC_COMMIT,'sourceTree':SOURCE_TREE,'files':public_files},indent=2)+'\n')
  record={'kind':'rc38-public-source-reproduction','version':release.VERSION,'passed':True,'coreSHA256':CORE,
  'moduleSHA256':current['index.js']['sha256'],'fetchedExactCommitFromGitHub':True,'allDistributionFilesIdentical':True,
  'acceptedLocalSourceCommit':LOCAL_COMMIT,'acceptedSourceTreeSHA':SOURCE_TREE,'publicSourceCommit':PUBLIC_COMMIT,'publicSourceTreeSHA':SOURCE_TREE,
  'sourceFiles':len(public_files),'distributionFiles':len(current),'declarationFiles':declarations,
  'unitTests':check['build']['unitTests'],'unitAssertions':check['build']['unitAssertions'],
  'pythonDiscoveredTests':python['discoveredTests'],'pythonSelectedTests':python['selectedTests'],
  'pythonSuccessfulTests':python['successfulTests'],'excludedHistoricalTests':len(excluded),
  'buildLocation':'Independent clean local checkout with the exact freshly fetched public Git tree',
  'separateBuildInFetchedCheckout':False,'freshFetchRepository':str(public),
  'sourceCheck':source_check_record,'independentBuild':build_record,
  'pythonSourceGate':python_record,'pythonSupportingArtifacts':python_support,
  'freshFetch':fetch_record,'producer':producer_record,
  'publicGitInventory':{'file':inventory_path.relative_to(staging).as_posix(),'sha256':digest(inventory_path)},
  'acceptance':{'file':args.acceptance.name+'/acceptance.json','sha256':acceptance_sha,'stages':len(receipt['steps']),'completeAcceptance':True},
  'inputSHA256':receipt['inputSHA256'],'acceptedInputBindings':bindings,'distribution':current,
  'distributionModes':modes(root),'allDistributionModesIdentical':True,
  'externalArtifactScope':'The exact accepted runtime and nine historical baseline distributions are supplied as release artifacts; they are not claimed to be public Git source files.',
  'originalFullHistoryRecovered':False,'completeHistoricalSuitePassed':False,'macOSWKWebViewChecked':False,'physicalPrinterChecked':False,
  'producerSHA256':digest(Path(__file__))}
  require(all(digest(path)==checksum for path,checksum in copied.items())
          and digest(args.source_check)==CHECK_SHA and digest(args.fetch_commands)==fetch_sha
          and digest(args.acceptance/'acceptance.json')==acceptance_sha
          and distribution(root)==current and distribution(Path(build['source']))==current
          and modes(root)==modes(Path(build['source']))==build['distributionModes']
          and git(public,'rev-parse','FETCH_HEAD').decode().strip()==PUBLIC_COMMIT,
          'Source proof inputs changed while recording')
  verify_acceptance(args.acceptance,root,release=release)
  path=staging/'public-source-reproduction.json';path.write_text(json.dumps(record,indent=2)+'\n')
  require(not output.exists() and not output.is_symlink(),'Reproduction output appeared while recording')
  staging.rename(output)
 finally:
  if staging.exists():shutil.rmtree(staging)
 path=output/'public-source-reproduction.json'
 print(json.dumps({'passed':True,'receipt':str(path),'sha256':digest(path),'publicSourceCommit':PUBLIC_COMMIT,'sourceFiles':len(public_files),'distributionFiles':len(current),'acceptedFrozenInputs':len(bindings)}))
if __name__=='__main__':main()
