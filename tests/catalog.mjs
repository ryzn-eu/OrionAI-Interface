import {profiles,mediaModels} from "../models.js";
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
function catalog(url){return JSON.parse(execFileSync("curl",["-fsSL","--max-time","20",url],{maxBuffer:10e6}))}
const {data}=catalog("https://router.huggingface.co/v1/models");
for(const id of [...Object.values(profiles).map(p=>p.model),"Qwen/Qwen3-Coder-480B-A35B-Instruct"]){
 assert(data.find(m=>m.id===id)?.providers.some(p=>p.status==="live"),id);
 console.log(id,"live");
}
for(const [kind,id] of Object.entries(mediaModels)){
 const provider=catalog("https://huggingface.co/api/models/"+id+"?expand=inferenceProviderMapping").inferenceProviderMapping["fal-ai"];
 assert.equal(provider.status,"live");assert.equal(provider.task,"text-to-"+kind);console.log(id,provider.status);
}
