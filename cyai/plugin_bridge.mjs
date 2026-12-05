import {createInterface} from 'node:readline';
// Transport only. Code Mode JavaScript is executed by the embedded native SDK.
const pending=new Set();
async function relay(line){
 let request;
 try{
  request=JSON.parse(line);
  const response=await fetch(process.env.CYAI_PLUGIN_URL,{method:'POST',headers:{'Content-Type':'application/json','Authorization':'Bearer '+process.env.CYAI_PLUGIN_TOKEN},body:JSON.stringify(request)});
  const body=await response.json();
  if(!response.ok)throw new Error(body.error||'Plugin indisponible');
  if(request.id!==undefined)process.stdout.write(JSON.stringify({jsonrpc:'2.0',id:request.id,result:body})+'\n');
 }catch(error){
  if(request?.id!==undefined)process.stdout.write(JSON.stringify({jsonrpc:'2.0',id:request.id,error:{code:-32000,message:String(error.message)}})+'\n');
 }
}
for await(const line of createInterface({input:process.stdin,crlfDelay:Infinity})){
 if(!line.trim())continue;
 const job=relay(line);pending.add(job);job.finally(()=>pending.delete(job));
 // Keep notifications concurrent with active requests, with a bounded relay queue.
 if(pending.size>=16)await Promise.race(pending);
}
await Promise.all(pending);
